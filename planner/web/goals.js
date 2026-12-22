// Goals: the tabs (Active, To fix, Closed), the page of a goal, the decisions and the notifications.
// Loaded before app.js: the functions here use its helpers (S, api, esc, render...) when they run.
"use strict";

const TYPE = { planned: "Planned", tracked: "Tracked", challenge: "Challenge", checklist: "Checklist" };
const UNIT = { day: "days", week: "weeks", month: "months" };
const badge = (t, c = "n") => `<span class="bdg hud ${c}">${esc(t)}</span>`;
const typeBadge = (t) => badge(TYPE[t] || t, t === "challenge" ? "gold" : "n");
const priBadge = (p) => `<span class="pri hud ${p}">${p}</span>`;
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
const unitN = (n, u) => `${n} ${n === 1 ? u : UNIT[u]}`;
const cap = (s) => s[0].toUpperCase() + s.slice(1);
const num1 = (v) => String(Math.round(v * 10) / 10);
const daysBetween = (a, b) => Math.round((pday(b) - pday(a)) / 864e5);
const gurl = (id, rest = "") => `/api/goals/${encodeURIComponent(id)}${rest}`;
const APPN = { health: "Health Tracker", expenses: "Expense Tracker", libremeal: "LibreMeal" };
const PAUSE = '<svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#9FB3D9" stroke-width="3" stroke-linecap="round" style="flex:none"><path d="M8 6v12M16 6v12"/></svg>';
const BELL = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 8a6 6 0 1 0-12 0c0 7-3 8-3 8h18s-3-1-3-8"/><path d="M10.3 20a2 2 0 0 0 3.4 0"/></svg>';

// a value of a tracked goal, as people write it
function fmtVal(v, m) {
  if (v == null) return "—";
  m = m || {};
  if (m.fmt === "time") return `${Math.floor(Math.round(v) / 60)}:${pad(Math.round(v) % 60)}`;
  if (m.fmt === "eur") return "€" + fmtN(v);
  return `${Math.abs(v) >= 1000 ? fmtN(v) : num1(v)}${m.unit ? " " + m.unit : ""}`;
}
// the period of a challenge: 05/01, or January
const perLabel = (p, u) => (u === "month" ? MS[pday(p).getMonth()] : ddmm(p));
const missedLabel = (d) => `${unitN(d.missed.length, d.unit)} missed`;

// ------------------------------------------------------------------ the list
function goalsView() {
  const G = S.goals;
  if (!G) return loading();
  const tab = S.ui.gtab, list = fixList();
  const left = list.filter((g) => !g.ok).length;
  const tabs = [["active", `Active ${G.active.length}`], ["fix", `To fix ${left}`], ["closed", `Closed ${G.closed.length}`]];
  const body = tab === "fix" ? fixView(list) : tab === "closed" ? closedView(G) : activeView(G);
  return `<div class="page"><div class="ghead"><h1 class="title hud">Season goals</h1>
    <div class="seg l">${tabs.map(([k, l]) => `<button type="button" class="hud ${tab === k ? "on" : ""}" aria-pressed="${tab === k}" data-a="gtab" data-k="${k}">${l}</button>`).join("")}</div>
    <div class="grow"></div>${tab === "fix" && left ? `<button type="button" class="btn l primary hud" data-a="fixall" ${S.ui.fixBusy ? "disabled" : ""}>${S.ui.fixBusy === "all" ? '<span class="spin"></span>' : ""}Save all</button>` : ""}${tab === "fix" ? "" : `<button type="button" class="btn l primary hud" data-a="gadd">Add goal</button>`}</div>
    ${body}</div>`;
}

const chips = (list, cur, a) => `<div class="chips l">${list.map(([k, l]) => `<button type="button" class="chip ${cur === k ? "on" : ""}" aria-pressed="${cur === k}" data-a="${a}" data-k="${k}">${l}</button>`).join("")}</div>`;

function activeView(G) {
  const kind = S.ui.gkind, rank = (g) => (g.flag ? 0 : 1);
  const gs = G.active.filter((g) => kind === "all" || g.type === kind)
    .sort((a, b) => rank(a) - rank(b) || a.priority.localeCompare(b.priority) || (a.deadline || "9").localeCompare(b.deadline || "9"));
  return chips([["all", "All"]].concat(Object.entries(TYPE)), kind, "gkind")
    + `<div class="ggrid">${gs.map((g) => `<button type="button" class="win goal" data-a="goal" data-id="${esc(g.id)}">
      <span class="gh">${priBadge(g.priority)}${typeBadge(g.type)}${g.flag ? badge(g.flag, g.flag === "Overdue" ? "red" : "gold") : ""}</span>
      <span class="gn">${esc(g.name)}</span><span class="pbar"><i style="width:${Math.max(g.pct ? 2 : 0, 100 * g.pct).toFixed(1)}%"></i></span>
      <span class="gx"><span>${esc(g.info)}</span><span>${g.starts ? `starts ${ddmm(g.starts)} · ` : ""}due ${ddmm(g.deadline)}</span></span></button>`).join("") || `<div class="empty">—</div>`}</div>`;
}

function closedView(G) {
  const f = S.ui.gfate, gs = G.closed.filter((g) => f === "all" || (f === "failed") === g.failed);
  return chips([["all", "All"], ["completed", "Completed"], ["failed", "Failed"]], f, "gfate")
    + `<div class="ggrid wide">${gs.map((g) => `<article class="win goal ${g.failed ? "failed" : "done"}">
      <span class="gh">${badge(g.failed ? "Failed" : "Completed", g.failed ? "red" : "green")}${priBadge(g.priority)}${typeBadge(g.type)}</span>
      <button type="button" class="gn glink" data-a="goal" data-id="${esc(g.id)}">${esc(g.name)}</button>
      <span class="pbar"><i style="width:${(100 * g.pct).toFixed(1)}%"></i></span>
      <dl class="kv"><dt>${g.failed ? "Failed" : "Completed"}</dt><dd>${ddmm(g.closed_on)}</dd>
        <dt>Deadline</dt><dd>${ddmm(g.deadline)}${g.was && g.was !== g.deadline ? `, was ${ddmm(g.was)}` : ""}</dd>
        <dt>XP</dt><dd class="x">${fmtN(g.xp)} / ${fmtN(g.max)}</dd></dl>
      <div><button type="button" class="btn l" data-a="reopen" data-id="${esc(g.id)}">Reopen</button></div></article>`).join("") || `<div class="empty">—</div>`}</div>`;
}

// ------------------------------------------------------------------ to fix
const MISS = { measurable: "Not measurable", time: "Not time-bound" };

// what is on the page: the goals to fix with what was typed, and those added since the tab was opened
function fixList() {
  const G = S.goals, F = S.ui.fix;
  G.fix.forEach((g) => {
    const f = F[g.id];
    if (!f || f.ok) F[g.id] = { ...g, start: g.start ?? "", target: g.target ?? "", mine: "", err: "", ok: false, at: f ? f.at : Object.keys(F).length };
  });
  const live = new Set(G.fix.map((g) => g.id));
  return Object.values(F).filter((f) => f.ok || live.has(f.id)).sort((a, b) => a.at - b.at);
}

function fixView(list) {
  const why = `<button type="button" class="whybox" data-a="fixwhy"><svg aria-hidden="true" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="#FFC861" stroke-width="2" stroke-linecap="round"><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 7.5v.5"/></svg><span class="grow">Why am I seeing this page?</span><span aria-hidden="true">›</span></button>`;
  const card = (g) => {
    if (g.ok) return `<section class="win fixc ok"><b class="hud">✓ Added to the plan</b><span class="grow">${esc(g.full)}</span><button type="button" class="btn l" data-a="fixundo" data-id="${esc(g.id)}">Undo</button></section>`;
    const id = esc(g.id), ask = g.unit && g.type === "tracked", busy = S.ui.fixBusy ? "disabled" : "";
    const fld = (k, l) => `<label class="lab">${l}<span class="unit"><input id="fx-${k}-${id}" class="field l num ${g.err && g[k] === "" ? "bad" : ""}" inputmode="decimal" autocomplete="off" data-i="fix" data-id="${id}" data-k="${k}" value="${esc(g[k])}">${esc(g.unit)}</span></label>`;
    return `<section class="win fixc"><div class="fl"><div class="gh">${priBadge(g.priority)}<span class="muted2">${esc(g.category)}</span></div>
        <div class="forig">${esc(g.orig)}</div>${g.miss.map((m) => badge("✕ " + MISS[m], "red")).join("")}</div>
      <div class="fr"><div class="farea"><textarea id="fx-text-${id}" class="${g.err && !ask ? "bad" : ""}" aria-label="Goal" rows="3" data-i="fix" data-id="${id}" data-k="text">${esc(g.text)}</textarea>
          <button type="button" class="redo" data-a="fixredo" data-id="${id}" aria-label="New suggestion" title="New suggestion" ${busy}>${S.ui.fixBusy === "redo-" + g.id ? '<span class="spin"></span>' : '<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M20 11a8 8 0 1 0-2.3 6.3"/><path d="M20 5v6h-6"/></svg>'}</button></div>
        ${g.mine ? `<button type="button" class="linkb" data-a="fixmine" data-id="${id}">Restore my text</button>` : ""}
        ${ask ? `<div class="row">${fld("start", "Current")}${fld("target", "Target")}</div>` : ""}
        ${g.err ? `<div class="err" role="alert">${esc(g.err)}</div>` : ""}
        <div class="row end"><label class="lab in">Type<select class="field l" data-c="fixtype" data-id="${id}">${Object.entries(TYPE).map(([k, l]) => `<option value="${k}" ${g.type === k ? "selected" : ""}>${l}</option>`).join("")}</select></label>
          <div class="grow"></div><button type="button" class="btn l danger" data-a="gdelete" data-id="${id}" ${busy}>Delete</button><button type="button" class="btn l primary hud" data-a="fixcheck" data-id="${id}" ${busy}>${S.ui.fixBusy === g.id ? '<span class="spin"></span>' : ""}Check</button></div></div></section>`;
  };
  return `<div class="fixs">${why}${list.map(card).join("") || `<div class="empty">Nothing to fix.</div>`}</div>`;
}

const numOr = (v) => { const n = parseValue(v, "n"); return Number.isFinite(n) ? n : null; };
const fixBody = (g) => ({ id: g.id, text: g.text, type: g.type, start: g.unit ? numOr(g.start) : null, target: g.unit ? numOr(g.target) : null });

// what is typed stays, also after the page is closed
const saveDraft = (g) => { if (!g.ok) api("POST", `/api/fix/${encodeURIComponent(g.id)}/draft`, fixBody(g)).catch(() => {}); };

async function fixCheck(ids, busy) {
  const F = S.ui.fix, items = ids.map((id) => F[id]);
  S.ui.fixBusy = busy; items.forEach((g) => { g.err = ""; }); render();
  try {
    const r = await api("POST", "/api/fix/check", { items: items.map(fixBody) });
    items.forEach((g) => { if (r.errors[g.id]) g.err = r.errors[g.id]; });
    r.added.forEach((id) => { F[id].ok = true; F[id].full = F[id].text; });
    await loadStatus(); S.goals = await api("GET", "/api/goals"); S.road = null;
    r.added.forEach((id) => { const g = S.goals.active.find((x) => x.id === id); if (g) F[id].full = g.text; });
    if (r.warning) toast(r.warning);
  } finally { S.ui.fixBusy = ""; render(); }
}

function whyModal() {
  const dl = (rows) => `<dl class="defs">${rows.map(([a, b]) => `<dt>${a}</dt><dd>${b}</dd>`).join("")}</dl>`;
  return `<h2 class="hud mt">Why am I seeing this page?</h2>
    <p>These goals are missing something the System needs to plan them. Fix them here and they join your season. Your note is never changed.</p>
    <div class="hud msub">A SMART goal is</div>${dl([["Specific", "says exactly what you want"], ["Measurable", "has a number or a clear result"], ["Achievable", "fits the time you have"], ["Relevant", "matters to you, so it is never checked"], ["Time-bound", "has a deadline"]])}
    <div class="hud msub">Goal types</div>${dl([["Planned", "hours of work, split into tasks: a certification"], ["Tracked", "a value you update, no tasks: your neck size"], ["Challenge", "the same thing for days, weeks or months, in a row or in total"], ["Checklist", "a few steps to tick, or just one: a trip, an appointment"]])}
    <div class="right"><button type="button" class="btn l primary hud" data-a="mclose" data-autofocus>Got it</button></div>`;
}

// ------------------------------------------------------------------ the page of a goal
const kpi = (l, v, c = "", b = "") => `<div class="win kpi"><span class="hud kl">${l}${b ? `<span class="bdg n">${esc(b)}</span>` : ""}</span><span class="hud kvv ${c}">${v}</span></div>`;
const dirc = (n) => (n > 0 ? "up" : n < 0 ? "dn" : "");

function goalPage() {
  const g = S.gd;
  if (!g || g.id !== S.goalId) return loading();
  const t = g.type, closed = g.done || g.failed, T = g.track, C = g.chal;
  const bs = [closed ? badge(g.failed ? "Failed" : "Completed", g.failed ? "red" : "green") : "", typeBadge(t), priBadge(g.priority)];
  if (!closed) {
    if (g.flag) bs.push(badge(g.flag, g.flag === "Overdue" ? "red" : "gold"));
    if (t === "planned" && !g.flag && g.expected && g.deadline > g.expected) bs.push(badge(`${plural(daysBetween(g.expected, g.deadline), "day")} ahead`, "green"));
    if (C && C.missed.length) bs.push(badge(missedLabel({ missed: C.missed, unit: C.unit }), "red"));
    if (T && T.late) bs.push(badge("Check-in late", "red"));
    if (T && T.no_recent) bs.push(badge("No recent data", "gold"));
    else if (T && T.ahead) bs.push(badge(`${plural(Math.abs(T.ahead), "day")} ${T.ahead > 0 ? "ahead" : "behind"}`, T.ahead > 0 ? "green" : "red"));
  }
  if (g.source) bs.push(badge(APPN[g.source.app]));
  if (g.source && !closed && g.sync && g.sync.error) bs.push(badge(g.sync.error, "red"));
  const end = closed ? kpi(g.failed ? "Failed" : "Completed", ddmm(g.closed_on), g.failed ? "dn" : "up") : "";
  const exp = closed ? "" : (g.starts ? kpi("Starts", ddmm(g.starts), "gd") : "") + kpi("Expected end", g.expected ? ddmm(g.expected) : "—", g.late ? "dn" : "");
  const dl = kpi("Deadline", ddmm(g.deadline) || "—"), xp = kpi("XP", `${fmtN(g.xp)} / ${fmtN(g.max)}`, "xpc", g.stats);
  const pc = kpi("Progress", Math.round(100 * g.pct) + "%");
  let ks = "", chart = "";
  if (t === "planned") {
    ks = end + pc + (g.count_of ? kpi("Steps", `${g.count_of.steps} / ${g.count_of.of}`) + kpi("Problems completed", `${g.count_of.done} / ${g.count_of.total}`) : kpi("Hours", `${num1(g.used)} / ${num1(g.hours)}`)) + exp + dl + xp;
    chart = burnChart(g);
  } else if (t === "tracked") {
    const m = T.metric || g.metric;
    ks = end + pc + kpi(T.no_recent ? "Last value" : "Value", T.last || T.current != null ? fmtVal(T.current, m) : "—")
      + (T.no_recent ? kpi("Last check-in", ddmm(T.last && T.last.day) || "—") : kpi("Expected", fmtVal(T.expected, m)))
      + (closed ? "" : kpi("Next check-in", ddmm(T.next) || "—", "gd")) + dl + xp;
    chart = trackChart(g);
  } else if (t === "challenge") {
    ks = end + (C.now && !closed ? kpi(`This ${C.unit}`, C.now, g.source.max && g.sync.value > g.source.max ? "dn" : "", g.sync.to ? `to ${ddmm(g.sync.to)}` : "") : "") + (C.total ? kpi(cap(UNIT[C.unit]), `${C.streak} / ${C.count}`, "gd")
      : kpi("Streak", `${C.streak} / ${C.count}`, "gd") + kpi("Best", C.best) + kpi("Attempts", C.runs.length)) + exp + dl + xp;
    chart = daysChart(g);
  } else {
    ks = end + pc + (g.any ? "" : kpi("Milestones", `${g.checks.filter((c) => c.done).length} / ${g.checks.length}`)) + dl + xp;
    chart = section(g.any ? "One of these" : "Milestones", "", stepRows(g, closed));
  }
  const order = goalOrder(), i = order.indexOf(g.id), nav = (d) => (order.length > 1 && i >= 0 ? order[(i + d + order.length) % order.length] : "");
  return `<div class="page"><div class="crumb"><button type="button" class="linkb plain" data-a="goalback">‹ Season goals</button><div class="grow"></div>
      <button type="button" class="btn l" data-a="goal" data-id="${esc(nav(-1))}" aria-label="Previous goal" ${nav(-1) ? "" : "disabled"}>‹</button><button type="button" class="btn l" data-a="goal" data-id="${esc(nav(1))}" aria-label="Next goal" ${nav(1) ? "" : "disabled"}>›</button></div>
    <div class="gtop"><div class="gtt"><div class="gh">${bs.join("")}</div><h1 class="title hud">${esc(g.name)}</h1><div class="gdesc">${esc(g.text)}</div></div>
      <div class="row">${closed ? `<button type="button" class="btn l" data-a="reopen" data-id="${esc(g.id)}">Reopen</button>`
        : `${t === "tracked" && !g.source ? `<button type="button" class="btn l primary hud" data-a="measure" data-id="${esc(g.id)}">Update value</button>` : ""}${g.can_start ? `<button type="button" class="btn l primary hud" data-a="gstart" data-id="${esc(g.id)}">Start now</button>` : ""}<button type="button" class="btn l" data-a="edit" data-id="${esc(g.id)}">Edit</button><button type="button" class="btn l" data-a="complete" data-id="${esc(g.id)}">Complete</button>`}<button type="button" class="btn l danger" data-a="gdelete" data-id="${esc(g.id)}">Delete</button></div></div>
    <div class="kpis">${ks}</div>${chart}<div class="lists">${goalLists(g, closed)}</div></div>`;
}

const goalOrder = () => { const G = S.goals; return G ? (G.closed.some((g) => g.id === S.goalId) ? G.closed : G.active).map((g) => g.id) : []; };
const section = (t, right, body) => `<section class="win chart"><div class="chd"><h2 class="hud">${t}</h2>${right}</div>${body}</section>`;
const legend = (rows) => rows.map(([t, c]) => `<span class="leg"><i class="${c}"></i>${t}</span>`).join("");
const segs = (names) => `<div class="seg l">${names.map((n, k) => `<button type="button" class="hud ${S.ui.gview === k ? "on" : ""}" aria-pressed="${S.ui.gview === k}" data-a="gview" data-k="${k}">${n}</button>`).join("")}</div>`;
// the drawing is as wide as the page, so that its text keeps its size on a phone
const chartW = () => { const m = document.querySelector("main.mainc"); const w = (m ? m.clientWidth : window.innerWidth) - (window.innerWidth > 900 ? 96 : 60); return Math.max(300, Math.min(1180, w)); };

function burnChart(g) {
  const u = g.count_of ? "" : " h", name = g.count_of ? "Steps left" : "Hours left";
  const b = g.burn, W = chartW(), H = 320, L = 52, R = W - 14, T = 16, B = H - 34, closed = g.done || g.failed, today = todayStr();
  const last = [g.deadline, closed ? b.real[b.real.length - 1][0] : today].filter(Boolean).sort().pop();
  const days = Math.max(1, daysBetween(b.start, last)), top = Math.max(b.top, 1);
  const X = (d) => L + (R - L) * Math.max(0, Math.min(days, daysBetween(b.start, d))) / days, Y = (h) => B - (B - T) * h / top;
  const pts = (a) => a.map(([d, h]) => `${X(d).toFixed(1)},${Y(h).toFixed(1)}`).join(" ");
  const step = [0.5, 1, 2, 5, 10, 15, 20, 25, 50, 100, 200].find((s) => top / s <= 5) || 500;
  let out = "";
  for (let h = 0; h <= top + 0.01; h += step) out += `<line x1="${L}" x2="${R}" y1="${Y(h)}" y2="${Y(h)}" class="gl"/><text x="${L - 8}" y="${Y(h) + 4}" text-anchor="end">${num1(h)}${u}</text>`;
  const n = Math.max(2, Math.min(6, Math.floor(W / 130)));
  const nx = closed ? -999 : X(today);
  for (let k = 0; k <= n; k++) { const x = L + (R - L) * k / n; if (Math.abs(x - nx) > 62) out += `<text x="${x}" y="${H - 10}" text-anchor="${k === 0 ? "start" : k === n ? "end" : "middle"}">${ddmm(iso(addDays(pday(b.start), Math.round(days * k / n))))}</text>`; }
  if (!closed) out += `<text x="${Math.max(L + 18, Math.min(R - 18, nx))}" y="${H - 10}" text-anchor="middle">Today</text>`;
  const real = b.real, e = real[real.length - 1];
  if (g.deadline) out += `<polyline points="${pts([[b.start, b.total], [g.deadline, 0]])}" class="ideal"/>`;
  if (!closed) out += `<line x1="${X(today)}" x2="${X(today)}" y1="${T}" y2="${B}" class="nowl"/>`;
  out += `<polygon points="${X(real[0][0])},${B} ${pts(real)} ${X(e[0])},${B}" class="area"/>`;
  out += `<polyline points="${pts(real)}" class="real"/><circle cx="${X(e[0])}" cy="${Y(e[1])}" r="5" fill="#fff"/>`;
  return section(name, `<div class="legs">${legend([[name, "l-real"], ["Ideal pace", "l-ideal"]])}</div>`,
    `<svg class="svgc" viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="${name}: ${num1(e[1])} of ${num1(b.total)}">${out}</svg>`);
}

function trackChart(g) {
  const T = g.track, m = T.metric || g.metric, names = ["Check-ins", "Progress"];
  const f = (v) => fmtVal(v, m);
  if (!T.metric || T.metric.start == null) return section("Check-ins", "", `<div class="empty">—</div>`);
  const a = m.start, z = m.target, frac = (v) => Math.max(0, Math.min(1, (v - a) / (z - a)));
  if (S.ui.gview === 1) {
    const pts = [["Start", f(a), ddmm(g.began), ""], [T.no_recent ? "Last value" : "Now", f(T.current), ddmm(T.last ? T.last.day : g.began), "w"], ["Expected", f(T.expected), ddmm(todayStr()), "gd"], ["Target", f(z), ddmm(g.deadline), "up"]];
    return section("Progress", segs(names), `<div class="prog" role="img" aria-label="${f(T.current)} of ${f(z)}"><i style="width:${100 * frac(T.current)}%"></i>${T.expected != null ? `<b style="left:${100 * frac(T.expected)}%"></b>` : ""}</div>
      <div class="pts">${pts.map(([l, v, d, c]) => `<div>${l}<br><b class="${c}">${v}</b><br>${d}</div>`).join("")}</div>`);
  }
  const W = chartW(), H = 330, L = 14, R = W - 10, B = 290, TOP = 44, n = T.rows.length, w = (R - L) / Math.max(1, n), bw = Math.min(52, Math.max(4, w * 0.62));
  const Y = (v) => B - (B - TOP) * Math.max(0.01, frac(v)), next = T.rows.findIndex((r) => r.state === "due" || r.state === "todo"), every = Math.ceil(46 / w), short = w < 62;
  const sv = (v) => (short && m.fmt === "eur" ? "€" + num1(v / 1000) + "k" : short ? fmtVal(v, { fmt: m.fmt }) : f(v));
  const bars = T.rows.map((r, i) => {
    const c = L + w * (i + 0.5), has = r.value != null, miss = r.state === "missed", y = Y(has ? r.value : r.expected), ey = Y(r.expected);
    const key = i === next || i === n - 1, lab = miss && w >= 46 ? "Missed" : has && (w >= 46 || T.rows.slice(i + 1).every((x) => x.value == null)) ? sv(r.value) : key && !miss ? sv(r.expected) : "";
    return `<g><rect x="${c - bw / 2}" y="${y}" width="${bw}" height="${Math.max(2, B - y)}" rx="3" class="cb ${has ? "has" : miss ? "miss" : i === next ? "next" : ""}"/><line x1="${c - bw / 2 - 4}" x2="${c + bw / 2 + 4}" y1="${ey}" y2="${ey}" class="em ${has || i === next ? "" : "off"}"/>
      ${lab ? `<text x="${Math.min(R - 20, c)}" y="${Math.min(y, ey) - 10}" text-anchor="middle" class="bl ${has ? "has" : miss ? "miss" : i === next ? "next" : ""}">${lab}</text>` : ""}
      ${i === n - 1 || (i % every === 0 && n - 1 - i >= every) ? `<text x="${Math.min(R - 16, c)}" y="${B + 24}" text-anchor="middle" class="${i === next ? "next" : ""}">${ddmm(r.day)}</text>` : ""}</g>`;
  }).join("");
  return section("Check-ins", `<div class="legs">${legend([["Your value", "l-val"], ["Expected", "l-exp"]])}</div>${segs(names)}`,
    `<svg class="svgc" viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Check-ins from ${f(a)} to ${f(z)}"><line x1="${L}" x2="${R}" y1="${TOP}" y2="${TOP}" class="tgt"/><line x1="${L}" x2="${R}" y1="${B}" y2="${B}" class="gl2"/><text x="${L}" y="${TOP - 26}" class="tgtt">Target ${f(z)}</text>${bars}</svg>`);
}

// the days, weeks or months of a challenge: a click ticks them or takes the tick away
function nextPeriod(p, u, n = 1) { const d = pday(p); return iso(u === "month" ? new Date(d.getFullYear(), d.getMonth() + n, 1) : addDays(d, n * (u === "week" ? 7 : 1))); }
function daysChart(g) {
  const C = g.chal, u = C.unit, closed = g.done || g.failed, on = new Set(C.ticks), lost = new Set(C.lost), miss = new Set(C.missed);
  const cell = (p, big, sub) => {
    const off = p > C.due || closed, o = on.has(p), m = miss.has(p);
    return `<button type="button" class="cell hud ${o ? "on" : m ? "miss" : ""} ${p === C.due ? "now" : ""}" data-a="tick" data-p="${p}" data-on="${o ? 1 : ""}" aria-pressed="${o}" aria-label="${perLabel(p, u)}${o ? ", done" : m ? ", missed" : ""}" ${off ? "disabled" : ""}>${big}<span>${m && sub ? "missed" : sub}</span></button>`;
  };
  if (u === "day" && (C.total || S.ui.gview === 1)) {
    const mo = S.ui.gmonth || C.due.slice(0, 7), y = +mo.slice(0, 4), k = +mo.slice(5, 7), n = new Date(y, k, 0).getDate(), lead = (new Date(y, k - 1, 1).getDay() + 6) % 7;
    const days = Array.from({ length: n }, (_, i) => cell(`${mo}-${pad(i + 1)}`, i + 1, miss.has(`${mo}-${pad(i + 1)}`) ? "missed" : "")).join("");
    return section("Days", C.total ? "" : segs(["Streak", "Calendar"]), `<div class="calnav"><button type="button" class="btn l" data-a="gmonth" data-d="-1" aria-label="Previous month">‹</button><b class="hud">${MF[k - 1]} ${y}</b><button type="button" class="btn l" data-a="gmonth" data-d="1" aria-label="Next month" ${mo >= C.due.slice(0, 7) ? "disabled" : ""}>›</button></div>
      <div class="cal">${DN.map((d) => `<span>${d}</span>`).join("")}${"<span></span>".repeat(lead)}${days}</div>`);
  }
  if (C.total) {      // any period up to the deadline can count
    let cells = "";
    for (let p = C.began, i = 0; (p <= (g.deadline || C.due) || i < C.count) && i < 60; i++, p = nextPeriod(p, u)) cells += cell(p, perLabel(p, u), "");
    return section(cap(UNIT[u]), "", `<div class="cells">${cells}</div>`);
  }
  // the streak starts at its first tick; before it, at the first period that can be ticked
  let p = C.first || C.due, cells = "";
  if (!C.first) while (lost.has(p)) p = nextPeriod(p, u);
  for (let i = 0; i < C.count; i++, p = nextPeriod(p, u)) cells += cell(p, i + 1, perLabel(p, u));
  return section(u === "day" ? "Days" : u === "week" ? "Weeks" : "Months", u === "day" ? segs(["Streak", "Calendar"]) : "", `<div class="cells">${cells}</div>`);
}

const stepRows = (g, closed) => `<div class="steps">${g.checks.map((c) => c.target ? `<div class="stp ${c.done ? "done" : ""}"><span class="grow">${esc(c.text)}</span><label class="unit"><input id="sv-${c.i}" class="field l num" inputmode="decimal" autocomplete="off" data-c="stepval" data-id="${esc(g.id)}" data-i="${c.i}" aria-label="${esc(c.text)}" value="${c.value ?? 0}" ${closed ? "disabled" : ""}>/ ${fmtN(c.target)} ${esc(c.unit || "")}</label></div>` : `<label class="stp ${c.done ? "done" : ""}"><input type="checkbox" data-c="step" data-id="${esc(g.id)}" data-i="${c.i}" ${c.done ? "checked" : ""} ${closed ? "disabled" : ""}><span class="grow">${esc(c.text)}</span><span class="muted2">${ddmm(c.date)}</span></label>`).join("")}</div>`;

const HIST = {
  completed: () => "Completed", failed: () => "Marked as failed", reopened: () => "Reopened", restart: () => "Started over",
  deadline: (h) => `Rescheduled: ${ddmm(h.from)} → ${ddmm(h.to)}`,
  hours: (h) => (h.to > h.from ? `${num1(h.to - h.from)} h added` : `${num1(h.from)} h → ${num1(h.to)} h`),
};

function goalLists(g, closed) {
  const box = (t, rows) => (rows.length ? `<section class="win lst"><h2 class="hud">${t}</h2>${rows.join("")}</section>` : "");
  const row = (a, b) => `<div class="lr"><span>${a}</span><span>${b}</span></div>`;
  const link = (x) => `<button type="button" class="lr" data-a="goal" data-id="${esc(x.id)}"><span>${esc(x.name)}</span><span>${x.priority}</span></button>`;
  const out = [];
  if (g.auto && g.auto.days.length) out.push(`<section class="win lst wide"><h2 class="hud">Done</h2>${g.auto.days.map((v) => `<div class="dr"><span class="hud">${dLabel(v.day)}</span>${didLine(v)}</div>`).join("")}</section>`);
  if (g.auto && g.auto.pc && !closed && !g.count_of) out.push(`<section class="win lst"><h2 class="hud">Recognized by</h2><div class="chips">${g.auto.found.map((x) => `<span>${esc(x)}</span>`).join("")}${g.auto.rules.map((x) => `<span class="mine">${esc(x)}</span>`).join("")}</div></section>`);
  if (g.next) out.push(box("Next tasks", closed ? [] : g.next.map((t) => row(dLabel(t.day) + (t.steps && t.step ? ` · ${esc(t.step)}` : ""), t.steps ? plural(t.steps, "step") : `${num1(t.hours)} h`))));
  if (g.type !== "checklist" && g.checks.length) out.push(`<section class="win lst"><h2 class="hud">Milestones</h2>${stepRows(g, closed)}</section>`);
  if (g.track) {
    const past = g.track.rows.filter((r) => r.state === "done" || r.state === "missed").reverse();
    out.push(box("Check-ins", past.slice(0, 6).map((r) => row(r.value == null ? "Missed" : fmtVal(r.value, g.track.metric), ddmm(r.day)))));
    out.push(box("Next check-ins", closed ? [] : g.track.rows.filter((r) => r.state === "due" || r.state === "todo").slice(0, 3).map((r) => row(r.expected == null ? "—" : fmtVal(r.expected, g.track.metric), ddmm(r.day)))));
  }
  if (g.chal && !g.chal.total) out.push(box("Attempts", g.chal.runs.map((r) => row(`From ${perLabel(r.from, g.chal.unit)}`, unitN(r.n, g.chal.unit)))));
  out.push(box("Depends on", g.depends.map(link)), box("Unlocks", g.unlocks.map(link)));
  if (closed) out.push(box("History", g.history.map((h) => row((HIST[h.t] || (() => h.t))(h), ddmm(h.at)))));
  return out.join("");
}

// ------------------------------------------------------------------ automatic progress: the doubts and what was understood
const seenRows = (seen) => `<div class="seen">${seen.map((s) => `<div><span>${esc(s.text || s.app)}</span><span>${s.day ? dLabel(s.day) + " · " : ""}${s.app === "127.0.0.1" ? "PC" : esc(s.app)}${s.min ? ` · ${hm(s.min)}` : ""}</span></div>`).join("")}</div>`;
function openAsk(qs) { if (!qs.length) return; S.ui.modal = { kind: "ask", qs, i: 0, text: "", pick: "", total: qs.length, done: 0 }; render(); }
function askModal(md) {
  const q = md.qs[md.i], goal = q.kind === "goal";
  const tabs = `<div class="tabs qt" role="tablist">${md.qs.map((x, i) => `<button type="button" role="tab" aria-selected="${i === md.i}" class="hud ${i === md.i ? "on" : ""}" data-a="asktab" data-n="${i}">${esc(x.about.replace(/ - Note Obsidian$/, "").slice(0, 24))}</button>`).join("")}</div>`;
  const title = goal ? (q.options.length === 1 ? `${hm(q.minutes)} for ${q.options[0].name}?` : `Which goal are these ${hm(q.minutes)} for?`) : `What did you do for ${q.goal}?`;
  const opts = goal ? (q.options.length === 1 ? [[q.options[0].id, "Yes"], ["", "No"]] : q.options.map((o) => [o.id, o.name]).concat([["", "None"]])) : q.options.map((o) => [o.name, o.name]);
  return `${tabs}<h2 class="hud mt">${esc(title)}</h2>${seenRows(q.seen)}
    <div class="row">${opts.map(([v, l]) => `<button type="button" class="btn l ${goal && !v ? "" : "primary"}" data-a="askgo" data-v="${esc(v)}">${esc(l)}</button>`).join("")}</div>
    ${goal ? `<label class="lab">Another goal<select class="field l" data-c="askgoal">${[["", "—"]].concat(((S.goals || {}).active || []).map((g) => [g.id, g.name])).map(([a, b]) => `<option value="${esc(a)}">${esc(b)}</option>`).join("")}</select></label>`
    : `<div class="row nw"><input id="md-text" class="field l grow" aria-label="What you did" data-i="md" data-k="text" autocomplete="off" maxlength="120" value="${esc(md.text)}"><button type="button" class="btn l primary hud" data-live data-a="askgo" ${md.text.trim() ? "" : "disabled"}>Save</button></div>`}
    ${merr(md)}<div class="right"><button type="button" class="btn l" data-a="askgo" data-skip="1">Skip</button><button type="button" class="btn l" data-a="mclose">Later</button></div>`;
}
async function sendAnswer(body) {
  const md = S.ui.modal, q = md.qs[md.i], before = S.status;
  try { md.qs = await api("POST", `/api/auto/questions/${q.id}`, body); } catch (e) { md.err = e.message; return render(); }
  md.i = Math.min(md.i, md.qs.length - 1); md.text = ""; md.err = "";
  if (!md.qs.length) S.ui.modal = null;
  S.road = null; await loadScreen();
  earn(null, before, await api("GET", "/api/status"));
}
function didModal(md) {
  const v = md.v;
  return mhead(badge("Auto", "green"), v.goal) + mkpis([["Day", dLabel(v.day)], v.how === "count" ? ["Progress", stepN(v.steps)] : ["Time", v.minutes ? hm(v.minutes) : "—"]])
    + (v.what.length ? `<ul class="whatl">${v.what.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>` : "") + seenRows(v.seen) + merr(md)
    + `<div class="right">${v.how === "count" ? "" : `<button type="button" class="btn l danger" data-a="didno" data-id="${v.id}">Not this goal</button>`}<button type="button" class="btn l primary hud" data-a="mclose">OK</button></div>`;
}
function findDid(id) {
  const all = [].concat(S.today ? S.today.tasks : [], S.week ? S.week.days.flatMap((d) => d.tasks) : []).map((t) => t.did).concat(S.gd && S.gd.auto ? S.gd.auto.days : []);
  return all.find((v) => v && String(v.id) === String(id));
}

// ------------------------------------------------------------------ the modals of a goal
const mhead = (b, t) => `<div class="mhead">${b}<h2 class="hud mt">${esc(t)}</h2></div>`;
const mkpis = (rows) => `<div class="mk">${rows.map(([l, v]) => `<div>${l}<br><b class="hud">${v}</b></div>`).join("")}</div>`;
const fxRows = (rows) => `<div class="fx">${rows.filter(Boolean).map(([a, b, bad]) => `<div><span>${a}</span><span class="${bad ? "bad" : ""}">${b}</span></div>`).join("")}</div>`;
const sizeKpi = (g) => (g.count_of ? ["Steps", `${g.count_of.steps} / ${g.count_of.of}`] : g.type === "planned" ? ["Hours", `${num1(g.used)} / ${num1(g.hours)}`] : g.type === "tracked" ? ["Value", fmtVal(g.current, g.metric)]
  : g.type === "challenge" ? [g.total ? cap(UNIT[g.unit]) : "Streak", `${g.streak} / ${g.count}`] : ["Milestones", g.info.replace(/ milestones?$/, "")]);
const WHYB = { deadline: ["Overdue", "red"], hours: ["Hours used up", "gold"], risk: ["At risk", "gold"], reached: ["Target reached", "green"], late: ["Late", "red"] };
const decBadge = (d) => (d.kind === "missed" ? badge(missedLabel(d), "red") : badge(...WHYB[d.kind]));
const tomorrow = () => iso(addDays(pday(todayStr()), 1));

async function openDecision(d) {
  S.ui.modal = { kind: "dec", d, g: null, pick: d.kind === "reached" ? "full" : "", date: "", hours: "", week: d.week_max ? String(d.week_max) : "" };
  render();
  const g = await api("GET", gurl(d.goal_id)), md = S.ui.modal;
  if (!md || md.d !== d) return;
  md.g = g;
  if (d.kind === "deadline" && g.type === "planned" && g.hours > g.used) md.hours = "";
  render();
}

// the choices of a decision; fx: what each one would change, from the server
function decOptions(md) {
  const { d, g, pv } = md, left = g.max - g.xp, out = [];
  const spent = g.type === "planned" && g.used >= g.hours;
  const H = parseFloat(String(md.hours).replace(",", ".")), WK = parseFloat(String(md.week).replace(",", "."));
  const moved = (pv && pv.moved) || [];
  const others = () => (moved.length ? moved.slice(0, 3).map((m) => [esc(m.name), `${ddmm(m.from)} → ${ddmm(m.to)}`, true]) : [["Other goals", "none moves"]]);
  const expected = (p) => (p && g.type !== "checklist" && g.type !== "tracked" ? ["Expected end", p.expected ? ddmm(p.expected) : "—", p.late] : null);
  const split = () => (pv && H > 0 ? [["XP per hour", fmtN(pv.rate)], ["XP on completion", fmtN(pv.bonus)], ["Total XP", fmtN(pv.max)]] : []);
  const hoursF = { k: "hours", l: "Hours still needed", v: md.hours, ai: true }, dateF = { k: "date", l: "New deadline", v: md.date, date: true };
  const full = { id: "full", t: "Complete", r: `+${fmtN(left)} XP`, ok: ["POST", "/complete"], msg: `${d.name} completed` };
  const date = { id: "date", t: "Reschedule", r: "", f: spent ? [dateF, hoursF] : [dateF], body: { deadline: md.date, ...(spent ? { add_hours: H } : {}) }, bad: !(md.date > todayStr()) || (spent && !(H > 0)),
    fx: () => [expected(pv), g.hard && md.date > g.hard ? ["Hard limit in the note", ddmm(g.hard), true] : null, ...others(), ...(spent ? split() : [])], msg: `${d.name}: new deadline ${ddmm(md.date)}` };
  if (d.kind === "reached") return [full];
  if (d.kind === "hours") return [full, { id: "add", t: "Add hours", r: "", f: [hoursF], body: { add_hours: H }, bad: !(H > 0),
    fx: () => [["Progress", `100% → ${Math.round(100 * g.used / (g.used + H))}%`], expected(pv), ...split()], msg: `${d.name}: ${md.hours} h added` }];
  if (d.kind === "risk") {
    if (g.type === "planned" && !g.count_of) out.push({ id: "week", t: "More hours per week", r: `now ${num1(g.week_max || 0)} h`, f: [{ k: "week", l: "Hours per week", v: md.week }], body: { week_max: WK }, bad: !(WK > 0),
      fx: () => [expected(pv), ["Deadline", ddmm(g.deadline)], ...others()], msg: `${d.name}: ${md.week} h per week` });
    return out.concat([date]);
  }
  return [full, date, { id: "fail", t: "Mark as failed", r: `keep ${fmtN(g.xp)} XP`, ok: ["POST", "/fail"], msg: `${d.name} marked as failed` }];
}

function decModal(md) {
  const { d, g } = md;
  if (!g) return mhead(decBadge(d), d.name) + `<div class="muted"><span class="spin"></span></div>`;
  if (d.kind === "missed") return mhead(decBadge(d), d.name) + mkpis([["Missed", d.missed.slice(0, 4).map((p) => perLabel(p, d.unit)).join(", ") + (d.missed.length > 4 ? "…" : "")], ["Streak", `${d.streak} / ${d.count}`], ["XP", `${fmtN(g.xp)} / ${fmtN(g.max)}`]])
    + `<div class="right"><button type="button" class="btn l" data-a="mclose">Decide later</button><button type="button" class="btn l" data-a="decover">Start over</button><button type="button" class="btn l primary hud" data-a="goal" data-id="${esc(d.goal_id)}">Decide</button></div>`;
  const opts = decOptions(md), cur = opts.find((o) => o.id === md.pick), off = !cur || cur.bad || md.busy;
  const field = (f) => `<label class="lab">${f.l}<input id="md-${f.k}" class="field l" style="width:170px" data-i="md" data-k="${f.k}" value="${esc(f.v)}" ${f.date ? `type="date" min="${tomorrow()}"` : 'inputmode="decimal" autocomplete="off"'}></label>`
    + (f.ai ? `<button type="button" class="btn l" data-a="mdai" ${md.busy || !S.status.ai ? "disabled" : ""}>${md.busy === "ai" ? '<span class="spin"></span>' : ""}Estimate with AI</button>` : "");
  const opt = (o) => `<div class="opt ${o === cur ? "on" : ""}"><button type="button" data-a="mdpick" data-k="${o.id}" aria-pressed="${o === cur}"><i></i><b class="grow">${o.t}</b><span>${o.r}</span></button>
    ${o === cur && o.f ? `<div class="obody"><div class="row bot">${o.f.map(field).join("")}</div><div data-live>${o.bad ? "" : fxRows(o.fx())}</div></div>` : ""}</div>`;
  return mhead(decBadge(d), d.name) + mkpis([sizeKpi(g), ["Deadline", ddmm(g.deadline)], ["XP", `${fmtN(g.xp)} / ${fmtN(g.max)}`]])
    + `<div class="opts">${opts.map(opt).join("")}</div>${merr(md)}<div class="right"><button type="button" class="btn l" data-a="mclose">Decide later</button><button type="button" class="btn l primary hud" data-live data-a="mdok" ${off ? "disabled" : ""}>Confirm</button></div>`;
}

// asks the server what a choice would change (after a pause in the typing)
function previewSoon() {
  clearTimeout(previewSoon.t);
  const md = S.ui.modal;
  if (!md || !md.g) return;
  const body = md.kind === "dec" ? (decOptions(md).find((o) => o.id === md.pick && !o.bad) || {}).body : md.kind === "edit" ? editBody(md) : null;
  md.pv = null;
  if (!body) return;
  previewSoon.t = setTimeout(() => guard(async () => {
    const pv = await api("POST", gurl(md.g.id, "/preview"), body);
    if (S.ui.modal === md) { md.pv = pv; patchModal(); }
  }), 250);
}

// ---- edit
function openEdit(g) {
  const m = g.metric || {};
  S.ui.modal = { kind: "edit", g, v: { name: g.name, priority: g.priority, deadline: g.deadline || "", hours: g.hours ?? "", week_max: g.week_max ?? "", not_before: g.not_before || "", end_by: g.end_by || "", start: showValue(m.start, m.fmt), target: showValue(m.target, m.fmt),
    src: !g.source ? "" : g.source.what === "best" ? `best-${g.source.distance}` : g.source.what, km: g.source && g.source.min ? num1(g.source.min) : "", eur: g.source && g.source.max ? num1(g.source.max) : "", n: g.source && g.source.min ? num1(g.source.min) : "", before: (g.source && g.source.before) || "00:30", total: g.total ? "1" : "", cadence: g.cadence, count: g.count ?? "", steps: (g.checks || []).map((c) => ({ text: c.text, date: c.date || "" })) } };
  render();
}
function stepsBody(g, v, out) {
  const steps = v.steps.filter((s) => s.text.trim()).map((s) => ({ text: s.text.trim(), date: s.date || null }));
  if (JSON.stringify(steps) !== JSON.stringify(g.checks.map((c) => ({ text: c.text, date: c.date || null })))) out.steps = steps;
}
function editBody(md) {
  const { g, v } = md, out = {}, n = (x) => parseFloat(String(x).replace(",", ".")), fmt = (g.metric || {}).fmt;
  if (v.name.trim() && v.name.trim() !== g.name) out.name = v.name.trim();
  if (v.priority !== g.priority) out.priority = v.priority;
  if (v.deadline && v.deadline !== g.deadline) out.deadline = v.deadline;
  if (g.type === "planned") {
    if (n(v.hours) > 0 && n(v.hours) !== g.hours) out.hours = n(v.hours);
    if (n(v.week_max) > 0 && n(v.week_max) !== g.week_max) out.week_max = n(v.week_max);
    for (const k of ["not_before", "end_by"]) if (v[k] !== (g[k] || "")) out[k] = v[k] || null;
    stepsBody(g, v, out);
  } else if (g.type === "tracked") {
    for (const k of ["start", "target"]) { const x = parseValue(v[k], fmt); if (Number.isFinite(x) && x !== (g.metric || {})[k]) out[k] = x; }
    if (v.cadence !== g.cadence) out.cadence = v.cadence;
  } else if (g.type === "challenge") { if (n(v.count) > 0 && n(v.count) !== g.count) out.count = Math.round(n(v.count)); if (!!v.total !== !!g.total) out.total = !!v.total; stepsBody(g, v, out); }
  else stepsBody(g, v, out);
  if (g.type === "tracked" || g.type === "challenge") {
    const was = g.source || null, src = !v.src ? null : v.src === "run_km" ? { what: "run_km", min: n(v.km) } : v.src === "spend" ? { what: "spend", max: n(v.eur) } : v.src === "gym" || v.src === "diet" || v.src === "steps" ? { what: v.src, min: n(v.n) }
      : v.src === "bed" ? { what: "bed", before: v.before } : v.src === "weight" ? { what: "weight" } : v.src === "lift" || v.src === "reps" ? was : { what: "best", distance: +v.src.slice(5) };
    const key = (s) => (s ? [s.what, s.min || 0, s.max || 0, s.distance || 0, s.before || "", s.exercise || ""].join() : "");
    if (key(src) !== key(was)) { if (src && ((["run_km", "gym", "diet", "steps"].includes(src.what) && !(src.min > 0)) || (src.what === "bed" && !src.before) || (src.what === "spend" && !(src.max > 0)))) return {}; out.source = src; }
  }
  return out;
}
// what another app can give to this goal
const sourcesOf = (g) => (g.type === "challenge" && g.unit === "day" ? [["steps", "Health Tracker: steps"], ["bed", "Health Tracker: asleep by"]] : g.type === "challenge" ? [["run_km", "Health Tracker: km run"], ...(g.unit === "week" ? [["gym", "Health Tracker: workouts"], ["diet", "LibreMeal: diet score"]] : []), ...(g.unit === "month" ? [["spend", "Expense Tracker: expenses"]] : [])]
  : g.type === "tracked" && (g.metric || {}).fmt === "time" ? [1, 5, 10].map((k) => [`best-${k * 1000}`, `Health Tracker: best ${k} km`])
  : g.type === "tracked" ? [...((g.metric || {}).unit === "kg" ? [["weight", "LibreMeal: weight"]] : []), ...(g.source && g.source.exercise ? [[g.source.what, "Health Tracker: " + g.source.exercise.replace(/_/g, " ")]] : [])] : []);
function editModal(md) {
  const { g, v, pv } = md;
  const f = (k, l, w, extra = 'inputmode="decimal" autocomplete="off"') => `<label class="lab" style="${w}">${l}<input id="md-${k}" class="field l" style="width:100%" data-i="md" data-k="${k}" value="${esc(v[k])}" ${extra}></label>`;
  const sel = (k, l, opts) => `<label class="lab">${l}<select class="field l" data-c="md" data-k="${k}">${opts.map(([a, b]) => `<option value="${a}" ${v[k] === a ? "selected" : ""}>${b}</option>`).join("")}</select></label>`;
  let body = "";
  if (g.type === "planned") body = (g.count_of ? "" : f("hours", "Hours in all", "width:130px") + f("week_max", "Most hours a week", "width:150px"))
    + f("not_before", "Starts", "width:170px", 'type="date"') + f("end_by", "Ends", "width:170px", `type="date" min="${todayStr()}"`);
  else if (g.type === "tracked") body = f("start", "Start", "width:120px") + f("target", "Target", "width:120px") + sel("cadence", "Check-in", [["month", "Every month"], ["week", "Every week"]]);
  else if (g.type === "challenge") body = f("count", cap(UNIT[g.unit]), "width:100px") + sel("total", "Count", [["", "In a row"], ["1", "In total"]]);
  const srcs = sourcesOf(g);
  if (srcs.length) body += sel("src", "Source", [["", "By hand"], ...srcs]) + (v.src === "run_km" ? f("km", `Km each ${g.unit}`, "width:120px") : v.src === "spend" ? f("eur", "Most € a month", "width:130px") : v.src === "gym" ? f("n", "Workouts a week", "width:140px") : v.src === "diet" ? f("n", "Score", "width:100px") : v.src === "steps" ? f("n", "Steps a day", "width:130px") : v.src === "bed" ? f("before", "Asleep by", "width:130px", 'type="time"') : "");
  const steps = g.type === "tracked" ? "" : `<div class="esteps">${v.steps.map((s, i) => `<div class="row nw"><input id="md-st${i}" class="field l grow" aria-label="Milestone" data-i="mdstep" data-k="text" data-n="${i}" value="${esc(s.text)}"><input class="field l" aria-label="Date" type="date" data-i="mdstep" data-k="date" data-n="${i}" id="md-sd${i}" value="${esc(s.date)}"><button type="button" class="del" data-a="mdstepx" data-n="${i}" aria-label="Remove milestone">×</button></div>`).join("")}
    <div><button type="button" class="btn l" data-a="mdstepadd">Add milestone</button></div></div>`;
  const fx = pv && g.type !== "tracked" && g.type !== "checklist" ? fxRows([["Expected end", pv.expected ? ddmm(pv.expected) : "—", pv.late]].concat(g.type === "planned" && !g.count_of ? [["XP per hour", fmtN(pv.rate)]] : [])) : "";
  return mhead(typeBadge(g.type), "Edit goal") + `<div class="row">${f("name", "Name", "flex:1 1 280px", 'autocomplete="off" maxlength="80"')}${sel("priority", "Priority", [["P1", "P1"], ["P2", "P2"], ["P3", "P3"]])}</div>
    <div class="row">${f("deadline", "Deadline", "width:170px", `type="date" min="${tomorrow()}"`)}${body}</div>${steps}<div data-live>${fx}</div>${merr(md)}
    <div class="right"><button type="button" class="btn l" data-a="mclose">Cancel</button><button type="button" class="btn l primary hud" data-live data-a="mdsave" ${Object.keys(editBody(md)).length ? "" : "disabled"}>Save</button></div>`;
}

// ---- an event of the calendar
function eventModal(md) {
  const f = (k, l, w, extra) => `<label class="lab" style="${w}">${l}<input id="md-${k}" class="field l" style="width:100%" data-i="md" data-k="${k}" value="${esc(md[k])}" ${extra}></label>`;
  return `<h2 class="hud mt">${md.id ? "Edit event" : "Add event"}</h2><div class="row">${f("text", "Event", "flex:1 1 100%", 'autocomplete="off" maxlength="300" data-autofocus')}${f("day", "Date", "width:170px", 'type="date"')}${f("time", "Time", "width:130px", 'type="time"')}</div>${merr(md)}
    <div class="right">${md.id && !md.done ? `<button type="button" class="btn l danger" data-a="evdel">Delete</button>` : ""}<button type="button" class="btn l" data-a="mclose">Cancel</button><button type="button" class="btn l primary hud" data-live data-a="evok" ${md.text.trim() && md.day ? "" : "disabled"}>Save</button></div>`;
}

// ---- a new goal
function addModal(md) {
  const G = S.goals, cats = [...new Set([...G.active, ...G.fix, ...G.closed].map((g) => g.category))].sort(), dis = md.busy ? "disabled" : "";
  const sel = (k, l, opts) => `<label class="lab">${l}<select class="field l" data-c="md" data-k="${k}" ${dis}>${opts.map(([a, b]) => `<option value="${esc(a)}" ${md[k] === a ? "selected" : ""}>${esc(b)}</option>`).join("")}</select></label>`;
  return `<h2 class="hud mt">Add goal</h2><div class="farea"><textarea id="md-text" aria-label="Goal" rows="3" maxlength="400" data-autofocus data-i="md" data-k="text" ${dis}>${esc(md.text)}</textarea></div>
    <div class="row">${sel("category", "Category", [["", "Choose"], ...cats.map((c) => [c, c])])}${sel("priority", "Priority", [["P1", "P1"], ["P2", "P2"], ["P3", "P3"]])}${sel("type", "Type", Object.entries(TYPE))}
      <label class="lab">Deadline<input id="md-date" class="field l" style="width:170px" type="date" min="${tomorrow()}" data-i="md" data-k="date" value="${esc(md.date)}" ${dis}></label></div>${merr(md)}
    <div class="right"><button type="button" class="btn l" data-a="mclose">Cancel</button><button type="button" class="btn l primary hud" data-live data-a="gaddok" ${md.text.trim() && md.category && !md.busy ? "" : "disabled"}>${md.busy ? '<span class="spin"></span>' : ""}Add</button></div>`;
}

// ---- reopen
function reopenModal(md) {
  const g = md.g, plan = g.type === "planned" && !g.count_of, h = parseFloat(String(md.hours).replace(",", ".")), rest = g.max - g.keep, off = !(md.date > todayStr()) || (plan && !(h > 0));
  const zero = g.type === "challenge", keep = zero ? 0 : g.keep;
  const fx = [["XP now", g.xp === keep ? fmtN(g.xp) : `${fmtN(g.xp)} → ${fmtN(keep)}`]].concat(plan ? [["XP per hour", h > 0 ? fmtN(rest * 0.8 / h) : "—"], ["XP on completion", fmtN(rest * 0.2)]] : [["XP left", fmtN(g.max - keep)]], [["Total XP", fmtN(g.max)]]);
  return mhead(badge(g.failed ? "Failed" : "Completed", g.failed ? "red" : "green"), `Reopen ${g.name}`) + mkpis([[g.failed ? "Failed" : "Completed", ddmm(g.closed_on)], ["Deadline", ddmm(g.deadline)], sizeKpi(g), ["XP", `${fmtN(g.xp)} / ${fmtN(g.max)}`]])
    + `<div class="row">${plan ? `<label class="lab">Hours still needed<input id="md-hours" class="field l" style="width:170px" inputmode="decimal" autocomplete="off" data-i="md" data-k="hours" value="${esc(md.hours)}"></label>` : ""}<label class="lab">New deadline<input id="md-date" class="field l" style="width:170px" type="date" min="${tomorrow()}" data-i="md" data-k="date" value="${esc(md.date)}"></label></div>
    <div class="sep" data-live>${fxRows(fx)}</div>${merr(md)}<div class="right"><button type="button" class="btn l" data-a="mclose">Cancel</button><button type="button" class="btn l primary hud" data-live data-a="reok" ${off ? "disabled" : ""}>Reopen</button></div>`;
}

// ---- a todo linked to a goal
function elabModal(md) {
  const gs = openGoals(), work = !md.goal || isPlanned(md.goal), h = parseFloat(String(md.hours).replace(",", "."));
  return `<h2 class="hud mt">Link to a goal</h2><div class="gdesc">${esc(md.text)}</div>
    <div class="row"><label class="lab" style="flex:1 1 260px">Goal<select class="field l" style="width:100%" data-c="md" data-k="goal"><option value="">Choose a goal</option>${gs.map((g) => `<option value="${esc(g.id)}" ${md.goal === g.id ? "selected" : ""}>${esc(g.name)}</option>`).join("")}</select></label>
      ${work ? `<label class="lab">Hours<input id="md-hours" class="field l" style="width:100px" inputmode="decimal" autocomplete="off" data-i="md" data-k="hours" value="${esc(md.hours)}"></label>` : ""}</div>
    ${md.busy ? `<div class="muted"><span class="spin"></span></div>` : ""}${merr(md)}
    <div class="right"><button type="button" class="btn l" data-a="mclose">Cancel</button><button type="button" class="btn l primary hud" data-live data-a="elabok" ${md.goal && (h > 0 || !work) ? "" : "disabled"}>Link</button></div>`;
}

const merr = (md) => `<div data-live class="err" role="alert">${esc(md.err || "")}</div>`;

// a letter typed in a modal changes only its results and its button: the fields stay as they are
function patchModal() {
  const box = document.querySelector(".modal [role=dialog]"), md = S.ui.modal;
  if (!box || !md || !GMODALS[md.kind]) return render();
  const t = document.createElement("template"); t.innerHTML = GMODALS[md.kind](md);
  const now = box.querySelectorAll("[data-live]"), next = t.content.querySelectorAll("[data-live]");
  if (now.length !== next.length) return render();
  now.forEach((el, i) => el.replaceWith(next[i]));
}

const GMODALS = { event: eventModal, dec: decModal, edit: editModal, reopen: reopenModal, add: addModal, elab: elabModal, why: whyModal, ask: askModal, did: didModal };

// ------------------------------------------------------------------ notifications
function decWhy(d) {
  const size = d.count_of ? `${d.count_of.steps} / ${d.count_of.of} steps` : d.type === "planned" ? `${num1(d.used)} / ${num1(d.hours)} h` : "";
  if (d.kind === "missed") return `${d.missed.slice(0, 3).map((p) => perLabel(p, d.unit)).join(", ")}${d.missed.length > 3 ? "…" : ""} · streak ${d.streak} / ${d.count}`;
  if (d.kind === "deadline") return [`Deadline was ${ddmm(d.deadline)}`, size].filter(Boolean).join(" · ");
  if (d.kind === "hours") return `${size} · deadline ${ddmm(d.deadline)}`;
  if (d.kind === "late") return `Check-in due ${ddmm(d.due)}`;
  if (d.kind === "reached") return `${d.value || (d.total ? `${d.streak} / ${d.count} ${UNIT[d.unit]}` : `streak ${d.streak} / ${d.count}`)} · deadline ${ddmm(d.deadline)}`;
  return `${d.expected ? `Expected ${ddmm(d.expected)}` : "Out of reach"} · deadline ${ddmm(d.deadline)}${d.expected ? ` · ${plural(daysBetween(d.deadline, d.expected), "day")} late` : ""}`;
}
const decRow = (d, lead) => `<div class="task">${lead}<span class="tx"><button type="button" class="t1 glink" data-a="goal" data-id="${esc(d.goal_id)}">${esc(d.name)}</button><span class="t2">${decWhy(d)}</span></span>${decBadge(d)}
  <button type="button" class="btn l primary hud" data-a="${d.kind === "late" ? "measure" : "decide"}" data-id="${esc(d.goal_id)}" data-k="${d.kind}">${d.kind === "late" ? "Update" : d.kind === "risk" ? "Review" : "Decide"}</button></div>`;

function notifView() {
  const N = S.status.notices, fresh = S.ui.fresh || new Set();
  const box = (t, c, rows) => `<section class="win tasks"><h2 class="hud boxh ${c}">${t}</h2>${rows}</section>`;
  return `<div class="page narrow"><h1 class="title hud glow">Notifications</h1>
    ${N.decisions.length ? box(`To decide ${N.decisions.length}`, "gd", N.decisions.map((d) => decRow(d, '<i class="dot gold"></i>')).join("")) : ""}
    ${N.alerts.length ? box("Alerts", "", N.alerts.map((d) => decRow(d, `<i class="dot ${fresh.has(d.key) ? "" : "read"}"></i>`)).join("")) : ""}
    ${N.decisions.length + N.alerts.length ? "" : `<section class="win tasks"><div class="empty">Nothing here.</div></section>`}</div>`;
}

// ------------------------------------------------------------------ actions
const findDecision = (id, kind) => { const N = S.status.notices; return N.decisions.concat(N.alerts).find((d) => d.goal_id === id && d.kind === kind); };
const undoGoal = (id) => async () => { await api("POST", gurl(id, "/undo")); };
const goalOf = (id) => (S.gd && S.gd.id === id ? S.gd : S.goals && S.goals.active.concat(S.goals.closed).find((g) => g.id === id));

const GA = {
  asktab: (el) => { S.ui.modal.i = +el.dataset.n; S.ui.modal.text = ""; render(); },
  askgo: (el) => { const md = S.ui.modal, q = md.qs[md.i], v = el.dataset.v; sendAnswer(el.dataset.skip ? { skip: true } : q.kind === "goal" ? { goal_id: v || null } : { text: v || md.text }); },
  didno: (el) => closeThen(el, () => api("DELETE", `/api/auto/activity/${el.dataset.id}`), "Removed"),
  gtab: (el) => { S.ui.gtab = el.dataset.k; if (el.dataset.k !== "fix") Object.keys(S.ui.fix).forEach((id) => { if (S.ui.fix[id].ok) delete S.ui.fix[id]; }); render(); },
  gkind: (el) => { S.ui.gkind = el.dataset.k; render(); },
  gfate: (el) => { S.ui.gfate = el.dataset.k; render(); },
  goal: (el) => { if (!el.dataset.id) return; S.ui.modal = null; openGoal(el.dataset.id); },
  goalback: () => go("goals"),
  gview: (el) => { S.ui.gview = +el.dataset.k; render(); },
  gmonth: (el) => { const [y, m] = (S.ui.gmonth || S.gd.chal.due.slice(0, 7)).split("-").map(Number); S.ui.gmonth = iso(new Date(y, m - 1 + +el.dataset.d, 1)).slice(0, 7); render(); },
  tick: (el) => { const id = S.gd.id, done = !el.dataset.on; change(el, () => api("POST", gurl(id, "/tick"), { period: el.dataset.p, done })); },

  fixwhy: () => { S.ui.modal = { kind: "why" }; render(); },
  fixredo: (el) => guard(async () => {
    const g = S.ui.fix[el.dataset.id];
    S.ui.fixBusy = "redo-" + g.id; render();
    try { const r = await api("POST", `/api/fix/${encodeURIComponent(g.id)}/suggest`); if (g.edited) g.mine = g.text; g.text = r.text; g.edited = false; g.err = ""; } finally { S.ui.fixBusy = ""; render(); }
  }),
  fixmine: (el) => { const g = S.ui.fix[el.dataset.id]; g.text = g.mine; g.mine = ""; g.edited = true; g.err = ""; render(); },
  fixcheck: (el) => guard(() => fixCheck([el.dataset.id], el.dataset.id)),
  fixall: () => guard(() => fixCheck(fixList().filter((g) => !g.ok).map((g) => g.id), "all")),
  fixundo: (el) => guard(async () => { const id = el.dataset.id; await api("POST", `/api/fix/${encodeURIComponent(id)}/undo`); await loadStatus(); S.goals = await api("GET", "/api/goals"); S.road = null; const f = S.ui.fix[id]; if (f) { f.ok = false; } render(); }),

  decide: (el) => { const d = findDecision(el.dataset.id, el.dataset.k); if (d) guard(() => openDecision(d)); },
  mdpick: (el) => { const md = S.ui.modal; md.pick = el.dataset.k; md.err = ""; if (md.pick === "date" && !md.date) md.date = suggestDate(md); render(); previewSoon(); },
  mdai: () => guard(async () => {
    const md = S.ui.modal; md.busy = "ai"; md.err = ""; render();
    try { md.hours = String((await api("POST", gurl(md.g.id, "/hours"))).hours); } catch (e) { md.err = e.message; } finally { md.busy = ""; }
    if (S.ui.modal === md) { render(); previewSoon(); }
  }),
  mdok: (el) => {
    const md = S.ui.modal, o = decOptions(md).find((x) => x.id === md.pick), id = md.g.id;
    if (!o || o.bad) return;
    closeThen(el, () => (o.ok ? api(o.ok[0], gurl(id, o.ok[1])) : api("PATCH", gurl(id), o.body)), o.msg, undoGoal(id));
  },
  decover: (el) => { const { d, g } = S.ui.modal; closeThen(el, () => api("POST", gurl(d.goal_id, "/restart")), `${d.name} starts over: −${fmtN(g.xp)} XP`, undoGoal(d.goal_id)); },

  edit: () => openEdit(S.gd),
  mdstepadd: () => { S.ui.modal.v.steps.push({ text: "", date: "" }); render(); const el = document.getElementById(`md-st${S.ui.modal.v.steps.length - 1}`); if (el) el.focus(); },
  mdstepx: (el) => { S.ui.modal.v.steps.splice(+el.dataset.n, 1); render(); },
  mdsave: (el) => { const md = S.ui.modal, body = editBody(md), id = md.g.id; closeThen(el, () => api("PATCH", gurl(id), body), `${body.name || md.g.name} changed`, undoGoal(id)); },
  complete: (el) => { const g = goalOf(el.dataset.id); S.ui.modal = { kind: "confirm", title: "Complete", text: g.name, ok: `Complete · +${fmtN(g.max - g.xp)} XP`, run: (btn) => change(btn, () => api("POST", gurl(g.id, "/complete")), `${g.name} completed`, undoGoal(g.id)) }; render(); },
  gstart: (el) => { const id = el.dataset.id, g = goalOf(id); change(el, () => api("POST", gurl(id, "/start")), `${g.name} started`, undoGoal(id)); },
  gadd: () => { S.ui.modal = { kind: "add", text: "", category: "", priority: "P2", type: "planned", date: "", err: "", busy: false }; render(); },
  gaddok: (el) => {
    const md = S.ui.modal; let id;
    closeThen(el, async () => {
      md.busy = true; md.err = ""; render();
      try { const r = await api("POST", "/api/goals", { text: md.text, category: md.category, priority: md.priority, type: md.type, deadline: md.date || null }); id = r.result.id; S.ui.gtab = "active"; S.ui.gkind = "all"; return r; }
      catch (e) { md.busy = false; if (S.ui.modal === md) render(); throw e; }
    }, (r) => `${r.result.name} added${r.result.warning ? " · estimated without AI" : ""}`, async () => { await api("DELETE", gurl(id)); });
  },
  gdelete: (el) => {
    const id = el.dataset.id, f = S.screen === "goals" && S.ui.fix[id], g = f ? { name: f.orig, xp: 0 } : goalOf(id);
    S.ui.modal = { kind: "confirm", title: "Delete", danger: true, text: g.name, ok: g.xp >= 1 ? `Delete · −${fmtN(g.xp)} XP` : "Delete",
      run: (btn) => change(btn, async () => { await api("DELETE", gurl(id)); if (S.screen === "goal") { S.screen = "goals"; ls.setItem("sys-screen", "goals"); } }, `${g.name.length > 60 ? g.name.slice(0, 60) + "…" : g.name} deleted`, undoGoal(id)) };
    render();
  },
  reopen: (el) => { const g = goalOf(el.dataset.id); S.ui.modal = { kind: "reopen", g, hours: g.type === "planned" && g.hours > g.used ? num1(g.hours - g.used) : "", date: g.deadline > todayStr() ? g.deadline : "" }; render(); },
  reok: (el) => { const md = S.ui.modal, id = md.g.id, h = parseFloat(String(md.hours).replace(",", ".")); if (S.screen === "goals") S.ui.gtab = "active"; closeThen(el, () => api("POST", gurl(id, "/reopen"), { deadline: md.date, ...(h > 0 ? { hours: h } : {}) }), `${md.g.name} reopened`, undoGoal(id)); },
  measure: (el) => guard(async () => {
    const g = S.gd && S.gd.id === el.dataset.id ? S.gd : await api("GET", gurl(el.dataset.id)), m = g.metric || {};
    S.ui.mval = showValue(g.current, m.fmt);
    S.ui.modal = { kind: "measure", goal: g.id, fmt: m.fmt || "n", unit: m.fmt === "eur" ? "€" : m.unit, title: g.name, gold: g.gold }; render();
  }),

  elab: (el) => guard(async () => {
    const t = S.today.tasks.find((x) => x.id === +el.dataset.id), md = S.ui.modal = { kind: "elab", id: t.id, text: t.text, goal: "", hours: "", busy: true, err: "" };
    render();
    if (!S.goals) S.goals = await api("GET", "/api/goals");
    try { const r = await api("POST", `/api/tasks/${t.id}/suggest`); md.goal = md.goal || r.goal_id || ""; md.hours = md.hours || String(r.hours); } catch (e) { md.err = e.message; }
    md.busy = false; if (S.ui.modal === md) render();
  }),
  elabok: (el) => { const md = S.ui.modal; closeThen(el, () => api("POST", `/api/tasks/${md.id}/link`, { goal_id: md.goal, hours: parseFloat(String(md.hours).replace(",", ".")) || null })); },
};

// a first date for "Reschedule": the expected end when there is one, else a month from now
function suggestDate(md) {
  const e = md.d.expected || md.g.expected, t = tomorrow();
  return e && e >= t ? e : iso(addDays(pday(todayStr()), 30));
}

function openGoal(id) {
  if (S.goalId !== id) { S.gd = null; S.ui.gview = 0; S.ui.gmonth = ""; }
  S.goalId = id; ls.setItem("sys-goal", id);
  go("goal");
}

// what is typed in the forms of this file (data-i); the page is not drawn again for every letter unless it must be
function goalInput(el) {
  const k = el.dataset.k, md = S.ui.modal;
  if (el.dataset.i === "fix") { const g = S.ui.fix[el.dataset.id]; g[k] = el.value; if (k === "text") { g.edited = true; g.mine = ""; } if (g.err) { g.err = ""; render(); } return; }
  if (!md) return;
  if (el.dataset.i === "mdstep") { md.v.steps[+el.dataset.n][k] = el.value; return patchModal(); }
  if (md.kind === "edit") md.v[k] = el.value; else md[k] = el.value;
  md.err = "";
  patchModal();
  if (md.kind === "dec" || md.kind === "edit") previewSoon();
}
