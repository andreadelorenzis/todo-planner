// System: the goal planner PWA. No build step; the API with the Bearer token kept on this device.
"use strict";

const STATS = ["INT", "FOR", "AGI", "CAR", "SPI"];
const ICON = {
  INT: "M9 18h6M10 21h4M12 3a6 6 0 0 0-3.5 10.9c.6.5 1 1.2 1 2.1h5c0-.9.4-1.6 1-2.1A6 6 0 0 0 12 3z",
  FOR: "M6.5 6.5v11M3.5 9v6M17.5 6.5v11M20.5 9v6M6.5 12h11",
  AGI: "M13 2L4.5 13.5H11L10 22l8.5-11.5H12z",
  CAR: "M3 8l4.5 4L12 5l4.5 7L21 8l-2 11H5z",
  SPI: "M12 2c.8 3.6 5.5 5.6 5.5 11a5.5 5.5 0 0 1-11 0c0-2.6 1.4-4.3 2.6-6 .2 2.4 1.6 3.4 2.9 3.4 0-2.8-.9-5.4 0-8.4z",
};
const NAV = [["today", "Today"], ["week", "Week"], ["cal", "Calendar"], ["road", "Roadmap"], ["goals", "Goals"], ["status", "Status"]];
const MS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const MF = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const DN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const DFULL = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const ROMAN = ["I", "II", "III", "IV", "V"];
const RANK_AT = [0, 20, 45, 75, 100];
const GEAR = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>';
const SPARKLE = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/></svg>';
const BURGER = '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg>';

const MODES = {
  wanderer: { name: "Steady", tasks: "2–3", wh: 10 },
  hunter: { name: "Intense", tasks: "4–5", wh: 24 },
  brutal: { name: "Brutal", tasks: "6–8", wh: 42 },
};
const DICON = {
  wanderer: '<circle cx="12" cy="12" r="9.5"/><path d="M15.8 8.2 13.6 13.6 8.2 15.8 10.4 10.4Z"/><circle cx="12" cy="12" r="0.8"/>',
  hunter: '<path d="M4 4 14.5 14.5"/><path d="M20 4 9.5 14.5"/><path d="M12.5 16.5 16.5 12.5"/><path d="M11.5 16.5 7.5 12.5"/><path d="M16 15 20 19"/><path d="M8 15 4 19"/><path d="M18.5 20.5 20.5 18.5"/><path d="M5.5 20.5 3.5 18.5"/>',
  brutal: '<path d="M12 3C7.6 3 4.5 6.1 4.5 10.2c0 2.4 1.1 4.2 2.8 5.3V19a1 1 0 0 0 1 1h7.4a1 1 0 0 0 1-1v-3.5c1.7-1.1 2.8-2.9 2.8-5.3C19.5 6.1 16.4 3 12 3Z"/><circle cx="9" cy="11" r="1.7"/><circle cx="15" cy="11" r="1.7"/><path d="M12 14v1.6"/><path d="M10 20v-2"/><path d="M14 20v-2"/>',
};
const REDO = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 11a8 8 0 1 0-2.3 6.3"/><path d="M20 4v7h-7"/></svg>';
const dIcon = (id, size) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${DICON[id]}</svg>`;

const ls = window.localStorage;
const S = {
  screen: ls.getItem("sys-screen") || "today",
  status: null, cal: [], today: null, week: null, weekStart: null, road: null, goals: null, gd: null, goalId: ls.getItem("sys-goal") || "", note: null, props: [], chat: [], diff: null,
  ui: {
    menu: false, pgOpen: window.innerWidth > 900, layout: ls.getItem("sys-layout") || "side", milesOpen: true,
    months: null, mAnchor: null, gsel: [], gAnchor: null, view: "week", rview: ls.getItem("sys-rview") || "gantt", pert: { v: null, sel: "", cut: null },
    gtab: "active", gkind: "all", gfate: "all", fix: {}, fixBusy: "", gview: 0, gmonth: "", doneOpen: true, worked: {}, vals: {}, fresh: null,
    asst: false, atab: "chat", sending: false, imp: null, impKind: "new", impOk: false, impBusy: "", impErr: "",
    modal: null, demo: false, lvQueue: [], disp: null, hold: null, flash: {}, glow: false, toast: "", undo: null, loginErr: "",
    cday: "", cmonth: "", mmonth: "", mday: "", draft: "", qa: "", mval: "", diffOpen: false, diffPick: null, diffSkip: true, diffBusy: false, tip: null,
  },
};

// ------------------------------------------------------------------ helpers
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmtN = (n) => Math.round(n).toLocaleString("en-US");
const pad = (n) => String(n).padStart(2, "0");
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const pday = (s) => { const [y, m, d] = String(s).slice(0, 10).split("-").map(Number); return new Date(y, m - 1, d); };
const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
const mondayOf = (d) => addDays(d, -((d.getDay() + 6) % 7));
const todayStr = () => (S.status && S.status.today) || iso(new Date());
const dLabel = (s) => { const d = pday(s); return `${DN[(d.getDay() + 6) % 7]} ${d.getDate()}`; };
const ddmm = (s) => { if (!s) return ""; const d = pday(s); return `${pad(d.getDate())}/${pad(d.getMonth() + 1)}`; };
const dtLabel = (s) => { if (!s) return "—"; const d = new Date(s); return `${pad(d.getDate())}/${pad(d.getMonth() + 1)} ${pad(d.getHours())}:${pad(d.getMinutes())}`; };
const keyOf = (s) => ({ INT: "INT", FOR: "STR", AGI: "AGI", CAR: "CHA", SPI: "SPI" }[s] || s);
// a little markdown for the assistant: **bold**, `code`
const mdText = (s) => esc(s).replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>").replace(/`([^`]+)`/g, "<code>$1</code>");
const svgIcon = (s, size) => `<svg class="sicon" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="#7FD4FF" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${ICON[s]}"/></svg>`;

class AuthError extends Error {}

async function api(method, path, body) {
  const r = await fetch(path, {
    method, headers: { Authorization: `Bearer ${ls.getItem("sys-token") || ""}`, ...(body !== undefined ? { "Content-Type": "application/json" } : {}) },
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  if (r.status === 401) throw new AuthError("invalid token");
  let data = null;
  try { data = await r.json(); } catch { /* empty */ }
  if (!r.ok) throw new Error((data && data.detail) || `error ${r.status}`);
  return data;
}

function toast(text, undo = null) {
  S.ui.toast = text; S.ui.undo = undo;
  render();
  clearTimeout(toast.t);
  toast.t = setTimeout(() => { S.ui.toast = ""; S.ui.undo = null; render(); }, undo ? 7000 : 4200);
}

async function guard(fn) {
  try { return await fn(); } catch (e) {
    if (e instanceof AuthError) { S.ui.loginErr = "Invalid token"; ls.removeItem("sys-token"); render(); return; }
    toast(e.message || String(e));
  }
}

// ------------------------------------------------------------------ data
async function loadStatus() { S.status = await api("GET", "/api/status"); }

async function loadScreen() {
  const s = S.screen;
  S.cal = await api("GET", "/api/calendar"); S.dayW = {};
  if (s === "goal") {
    const id = S.goalId;
    if (!id) return go("goals");
    const [g, all] = await Promise.all([api("GET", gurl(id)), api("GET", "/api/goals")]);
    S.goals = all;
    if (g.fix) { S.screen = "goals"; S.ui.gtab = "fix"; } else if (S.goalId === id) S.gd = g;
  } else if (s === "today") [S.today, S.goals] = await Promise.all([api("GET", "/api/today"), api("GET", "/api/goals")]);
  else if (s === "week") S.week = await api("GET", "/api/week" + (S.weekStart ? `?start=${S.weekStart}` : ""));
  else if (s === "road") S.road = await api("GET", "/api/roadmap");
  else if (s === "goals") S.goals = await api("GET", "/api/goals");
  else if (s === "set") S.note = await api("GET", "/api/note");
}

async function loadAssistant() {
  const [props, chat] = await Promise.all([api("GET", "/api/proposals"), api("GET", "/api/chat")]);
  S.props = props; S.chat = chat;
}

async function openDiff() {
  S.ui.diffOpen = true; S.ui.diffFresh = true; setTimeout(() => { S.ui.diffFresh = false; }, 400); S.ui.diffPick = (S.status && S.status.difficulty) || "hunter"; S.diff = null; render();
  S.diff = await api("GET", "/api/difficulty"); render();
}

async function refresh(withAsst) {
  await loadStatus();
  if (S.status.season && S.status.goals && !S.status.difficulty && !S.ui.diffSkip && !S.ui.diffOpen) openDiff();
  await loadScreen();
  if (withAsst || S.ui.asst) await loadAssistant();
  render();
  // a goal that stopped asks by itself what to do: the first time, then once a week; one goal a day
  const ask = S.status.notices && S.status.notices.ask;
  if (ask && S.ui.askDay !== todayStr() && !S.ui.modal && !S.ui.diffOpen && !S.ui.asst && !S.ui.lvQueue.length) { S.ui.askDay = todayStr(); await api("POST", "/api/notices/asked", { key: ask.key }); await openDecision(ask); }
}

// a change: sends it, loads the page again and shows the XP that moved. undo: a function that takes it back
async function change(el, fn, msg, undo) {
  const before = S.status, from = el && el.isConnected ? ghostOf(el) : el;
  const r = await guard(async () => { const x = await fn(); return x === undefined || x === null ? {} : x; });
  if (!r) { await guard(refresh); return null; }
  await guard(async () => {
    S.road = null;
    await loadScreen();
    const after = await api("GET", "/api/status"), down = after.tot < before.tot;
    S.ui.toast = ""; S.ui.undo = null;
    earn(from, before, after);
    const text = typeof msg === "function" ? msg(r) : msg;
    if (text) toast(down && !/XP/.test(text) ? `${text} · −${fmtN(before.tot - after.tot)} XP` : text, undo);
  });
  return r;
}
// the same from a modal, which closes when the change is done and stays open with the reason when it is refused
async function closeThen(el, fn, msg, undo) {
  const md = S.ui.modal, from = ghostOf(el);
  el.disabled = true;
  let r;
  try { r = await fn(); } catch (e) { if (S.ui.modal === md) { md.err = e.message; patchModal(); } return; }
  S.ui.modal = null;
  await change(from, async () => r || {}, msg, undo);
}

async function go(screen) {
  S.screen = screen; S.ui.menu = false; ls.setItem("sys-screen", screen);
  render();
  await guard(async () => { await loadScreen(); render(); });
  const m = document.querySelector("main.mainc"); if (m) m.scrollTop = 0;
}

// ------------------------------------------------------------------ the earn flow: orbs, bar, flashes, level screens
function orbs(fromEl, targetId, n, onTick, onDone) {
  const target = document.getElementById(targetId);
  if (!fromEl || !target || !document.body.animate || matchMedia("(prefers-reduced-motion: reduce)").matches) {
    for (let k = 1; k <= n; k++) onTick(k); onDone(); return;
  }
  const a = fromEl.getBoundingClientRect(), b = target.getBoundingClientRect();
  const x0 = a.left + a.width / 2, y0 = a.top + a.height / 2;
  let landed = 0;
  for (let i = 0; i < n; i++) {
    const el = document.createElement("div"); el.className = "orb"; document.body.appendChild(el);
    const x1 = b.left + b.width * (0.15 + 0.7 * Math.random()), y1 = b.top + b.height / 2;
    const sx = (Math.random() - 0.5) * 70, sy = (Math.random() - 0.5) * 50;
    const mx = (x0 + x1) / 2 + (Math.random() - 0.5) * 260, my = Math.min(y0, y1) - 60 - Math.random() * 120;
    const anim = el.animate([
      { transform: `translate(${x0}px,${y0}px) scale(0.2)`, opacity: 0 },
      { transform: `translate(${x0 + sx}px,${y0 + sy}px) scale(1.2)`, opacity: 1, offset: 0.18 },
      { transform: `translate(${mx}px,${my}px) scale(1)`, opacity: 1, offset: 0.6 },
      { transform: `translate(${x1}px,${y1}px) scale(0.5)`, opacity: 0.2 },
    ], { duration: 900 + Math.random() * 350, delay: i * 45, easing: "cubic-bezier(.45,0,.25,1)", fill: "both" });
    anim.onfinish = () => { el.remove(); landed++; onTick(landed); if (landed === n) onDone(); };
  }
}

// before: the status before the change; after: the status the server returned
function earn(fromEl, before, after) {
  // the source element is re-rendered away below: keep its place
  if (fromEl && fromEl.isConnected) fromEl = ghostOf(fromEl);
  const gain = Math.round(after.tot - before.tot);
  const statOf = (st, id) => st.stats.find((s) => s.id === id);
  const merged = { ...S.status, ...after };
  if (gain <= 0) {
    S.status = merged;
    const down = STATS.filter((s) => statOf(after, s).v < statOf(before, s).v).map((s) => `${keyOf(s)} ${statOf(before, s).v} → ${statOf(after, s).v}`);
    if (gain < 0) toast((down.length ? down.join(" · ") + " · " : "") + `${gain} XP`);
    else render();
    return;
  }
  const n = Math.max(3, Math.min(24, Math.round(gain / 30)));
  S.ui.hold = before;
  S.ui.disp = { tot: before.tot, lvl: before.level };
  S.status = merged;
  render();
  const tick = (k) => { S.ui.disp = { tot: before.tot + gain * k / n, lvl: before.level }; updateBar(); };
  const finish = () => {
    const flash = {};
    STATS.forEach((s) => { if (statOf(after, s).v > statOf(before, s).v) flash[s] = true; });
    const gains = Object.keys(flash).map((s) => `${keyOf(s)} ${statOf(before, s).v} → ${statOf(after, s).v}`);
    const rankUp = after.cls && before.cls && (after.cls.rank > before.cls.rank || after.cls.name !== before.cls.name);
    const queue = [];
    for (let L = before.level; L < after.level; L++) {
      const last = L + 1 === after.level;
      queue.push({ from: L, to: L + 1, gains: last ? gains : [], rank: last && rankUp ? after.cls : null });
    }
    if (!queue.length && rankUp) queue.push({ rankOnly: true, rank: after.cls, gains });
    S.ui.hold = null; S.ui.flash = flash; S.ui.glow = true;
    S.ui.disp = queue.length && !queue[0].rankOnly ? { tot: after.tot, lvl: before.level } : null;
    render();
    if (queue.length) setTimeout(() => { S.ui.lvQueue = queue; render(); }, 500);
    setTimeout(() => { S.ui.flash = {}; S.ui.glow = false; render(); }, 1400);
  };
  orbs(fromEl, document.getElementById("xpbar") ? "xpbar" : "xprail", n, tick, finish);
}

// for recordings: the whole level-up sequence on F9 (or Ctrl+Alt+L), on a copy of the status (nothing is saved)
function demoLevelUp() {
  if (!S.status || S.ui.lvQueue.length || S.ui.hold || S.ui.demo) return;
  const per = S.status.per > 1 ? S.status.per : 2000;
  const before = JSON.parse(JSON.stringify({ ...S.status, per, lmax: Math.max(S.status.lmax, S.status.level + 2) }));
  const after = JSON.parse(JSON.stringify(before));
  after.level = before.level + 1;
  after.tot = before.level * per + Math.round(per * 0.12);
  before.tot = Math.min(before.tot, before.level * per - 1);
  const st = after.stats.find((x) => x.id === "INT") || after.stats[0];
  st.v += 1; st.cap = Math.max(st.cap, st.v);
  S.ui.demo = true; S.status = before;
  let from = document.querySelector(".tk input[type=checkbox], .task input[type=checkbox], input[type=checkbox]");
  if (!from) {
    from = document.createElement("div");
    from.style.cssText = "position:fixed;left:40%;top:45%;width:10px;height:10px;pointer-events:none";
    document.body.appendChild(from); setTimeout(() => from.remove(), 3000);
  }
  earn(from, before, after);
}

function lvClose() {
  const q = S.ui.lvQueue, done = q[0], rest = q.slice(1);
  if (!done) return;
  S.ui.lvQueue = [];
  S.ui.disp = rest.length ? { tot: S.ui.disp ? S.ui.disp.tot : S.status.tot, lvl: done.to } : null;
  render();
  if (rest.length) setTimeout(() => { S.ui.lvQueue = rest; render(); }, 450);
  else if (S.ui.demo) { S.ui.demo = false; guard(async () => { await loadStatus(); render(); }); }
}

function barNumbers() {
  const M = S.ui.hold || S.status;
  const per = M.per || 1;
  const lvl = S.ui.disp ? S.ui.disp.lvl : M.level, tot = S.ui.disp ? S.ui.disp.tot : M.tot;
  const atMax = !S.ui.disp && M.level >= M.lmax;
  const inL = atMax ? per : Math.max(0, Math.min(per, tot - (lvl - 1) * per));
  return { M, lvl, inL, per, pct: (100 * inL / per).toFixed(2) + "%", atMax };
}

function updateBar() {
  const b = barNumbers();
  const fill = document.querySelector("#xpbar > div"); if (fill) fill.style.width = b.pct;
  const lab = document.querySelector(".xplabel"); if (lab) lab.textContent = xpLabel(b);
  const rail = document.querySelector("#xprail > span");
  if (rail) { if (S.ui.layout === "side") rail.style.height = b.pct; else rail.style.width = b.pct; rail.style.setProperty("--w", b.pct); }
}
const xpLabel = (b) => b.atMax ? "Max level" : `${fmtN(b.inL)} / ${fmtN(b.per)} XP to level ${b.lvl + 1}`;

// the level-up screen lives in its own host, outside the re-rendered app: rebuilding it would replay its animation
function lvlView() {
  const lv = S.ui.lvQueue[0];
  if (!lv) return "";
  {
    const sparks = Array.from({ length: 14 }, (_, i) => `<span class="spark" style="left:${20 + i * 4.5}%;animation-duration:${1.6 + (i % 5) * 0.35}s;animation-delay:${(i * 0.17).toFixed(2)}s"></span>`).join("");
    const M = S.status;
    const msg = lv.rankOnly ? `New rank: ${lv.rank.roman} · ${lv.rank.rank_name}.`
      : `Congratulations. You reached level ${lv.to}. ${M.lmax - lv.to ? `${M.lmax - lv.to} levels to the season maximum.` : "Season maximum reached."}${lv.rank ? ` New rank: ${lv.rank.rank_name}.` : ""}`;
    return `<div class="lvl" data-k="${lv.rankOnly ? "r" : lv.from + "-" + lv.to}" role="dialog" aria-modal="true" aria-label="${lv.rankOnly ? "Rank up" : "Level up"}"><div class="beam"></div><span class="ring"></span><span class="ring r2"></span><span class="ring r3"></span>${sparks}
      <div class="win lbox"><span class="hud" style="font-size:14px;color:var(--accent2);font-weight:700">[ System ]</span>
        <div class="big hud">${lv.rankOnly ? (lv.rank.name !== (S.ui.hold || M).cls?.name ? "New class" : "Rank up") : "Level up"}</div>
        ${lv.rankOnly ? `<div class="ft hud">${esc(lv.rank.name)}</div>` : `<div class="ft hud">Lv ${lv.from} → Lv ${lv.to}</div>`}
        <div style="font-size:14px;line-height:1.55">${esc(msg)}</div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:center">${lv.gains.map((g) => `<span class="gain hud">${esc(g)}</span>`).join("")}</div>
        <button type="button" class="btn primary hud" data-a="lvclose" data-autofocus style="height:42px;padding:0 28px;font-size:15px">Continue</button></div></div>`;
  }
}

function lvlRender() {
  let host = document.getElementById("lvlhost");
  if (!host) { host = document.createElement("div"); host.id = "lvlhost"; document.body.appendChild(host); }
  const lv = S.ui.lvQueue[0], k = lv && S.status ? (lv.rankOnly ? "r" : lv.from + "-" + lv.to) : "";
  if (host.dataset.k === k) return;
  host.dataset.k = k;
  host.style.cssText = k ? "position:fixed;inset:0;z-index:60" : "";
  host.innerHTML = k ? lvlView() : "";
  const auto = host.querySelector("[data-autofocus]"); if (auto) auto.focus();
}

// ------------------------------------------------------------------ render
function render() {
  const app = document.getElementById("app");
  // keep scroll positions, focus and what is being typed across re-renders
  const main = app.querySelector("main.mainc"), dbody = app.querySelector(".dbody");
  const keep = { main: main ? main.scrollTop : 0, dbody: dbody ? dbody.scrollTop : null, dAtEnd: dbody ? dbody.scrollTop + dbody.clientHeight >= dbody.scrollHeight - 30 : true };
  const act = document.activeElement, actId = act && act.id, sel = act && act.selectionStart != null ? [act.selectionStart, act.selectionEnd] : null;
  if (!ls.getItem("sys-token")) { app.innerHTML = loginView(); return; }
  if (!S.status) { app.innerHTML = `<div class="login win"><span class="hud boxt">[ System ]</span><span class="muted"><span class="spin"></span>Loading…</span></div>`; return; }
  const dx = app.querySelector(".modal"); keep.modal = dx ? dx.scrollTop : 0;
  app.innerHTML = header() + `<div class="bodyrow"><main class="mainc ${S.ui.layout === "card" && S.ui.pgOpen && S.status.season ? "cardpad" : ""}">${screen()}</main>${panel()}</div>` + assistant() + overlays();
  lvlRender();
  const m2 = app.querySelector("main.mainc"); if (m2) m2.scrollTop = keep.main;
  const d2 = app.querySelector(".dbody"); if (d2) d2.scrollTop = keep.dbody == null || keep.dAtEnd ? d2.scrollHeight : keep.dbody;
  const d3 = app.querySelector(".modal"); if (d3) d3.scrollTop = keep.modal;
  pertAfter();
  if (actId) { const el = document.getElementById(actId); if (el) { el.focus(); if (sel && el.setSelectionRange) try { el.setSelectionRange(sel[0], sel[1]); } catch { /* */ } } }
  const auto = app.querySelector("[data-autofocus]"); if (auto && !actId) auto.focus();
}

function loginView() {
  return `<form class="login win" data-f="login"><span class="hud boxt">[ System ]</span>
    <label for="tok" class="hud muted">Access token</label>
    <input id="tok" name="token" class="field" type="password" autocomplete="current-password" required>
    ${S.ui.loginErr ? `<span class="err">${esc(S.ui.loginErr)}</span>` : ""}
    <button class="btn primary hud">Enter</button></form>`;
}

function header() {
  const cur = (k) => (S.screen === k || (S.screen === "goal" && k === "goals") ? 'aria-current="page"' : ""), n = (S.status.notices || {}).count || 0;
  return `<header class="top">
    <nav aria-label="Navigation" class="navlinks">${NAV.map(([k, l]) => `<button type="button" class="navb hud" data-a="go" data-k="${k}" ${cur(k)}>${l}</button>`).join("")}</nav>
    <div class="grow"></div>
    <button type="button" class="iconbtn bell" data-a="notif" aria-label="Notifications${n ? `, ${n}` : ""}" title="Notifications" ${cur("notif")}>${BELL}${n ? `<span class="cnt">${n}</span>` : ""}</button>
    <button type="button" class="iconbtn gear" data-a="go" data-k="set" aria-label="Settings" title="Settings" ${cur("set")}>${GEAR}</button>
    <button type="button" class="burger" data-a="menu" aria-label="Menu" aria-expanded="${S.ui.menu}">${BURGER}</button>
    ${S.ui.menu ? `<div class="mmenu win" role="menu">${NAV.concat([["set", "Settings"]]).map(([k, l]) => `<button type="button" role="menuitem" class="hud" data-a="go" data-k="${k}" ${cur(k)}>${l}</button>`).join("")}</div>` : ""}
  </header>`;
}

function screen() {
  if (!S.status.season && S.screen !== "set") return `<div class="page narrow"><h1 class="title hud glow">Quest info</h1>
    <section class="win set"><span class="st hud">No goals yet</span><div><button class="btn primary hud" data-a="go" data-k="set">Import the goals note</button></div></section></div>`;
  return ({ today: todayView, week: weekView, cal: calView, road: roadView, goals: goalsView, goal: goalPage, notif: notifView, status: statusView, set: settingsView }[S.screen] || todayView)();
}

// ------------------------------------------------------------------ Today
const hoursOf = (t) => { const v = parseFloat(String(S.ui.worked[t.id] ?? "").replace(",", ".")); return v > 0 ? v : t.planned || 0; };
// the XP a row would give with what is typed now
function rowXp(t) {
  if (t.done) return t.xp;
  if (t.rate != null) return Math.round(hoursOf(t) * t.rate);
  if (t.kind !== "value") return t.xp;
  const v = parseValue(S.ui.vals[t.goal_id] ?? "", t.fmt);
  if (!Number.isFinite(v) || t.start == null || t.target == null || t.target === t.start) return 0;
  const f = (x) => Math.max(0, Math.min(1, (x - t.start) / (t.target - t.start)));
  return Math.round(t.max * (f(v) - f(t.current == null ? t.start : t.current)));
}
const xpText = (n) => (n ? `${n > 0 ? "+" : "−"}${fmtN(Math.abs(n))} XP` : "");

const hm = (min) => { const m = Math.round(min); return m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? " " + pad(m % 60) : ""}`; };
const stepN = (n) => `${n > 0 ? "+" : n < 0 ? "−" : ""}${plural(Math.abs(n), "step")}`;
// what was done, as the app understood it; a click shows from what
const didLine = (v) => `<button type="button" class="did" data-a="did" data-id="${v.id}">${v.minutes ? `<b>${hm(v.minutes)}</b>` : v.steps != null ? `<b>${stepN(v.steps)}</b>` : ""}${v.what.length ? `<span>${v.what.map(esc).join(" · ")}</span>` : ""}</button>`;

function taskRow(t) {
  if (t.kind === "did") return `<div class="task done auto"><span class="ck" aria-hidden="true">✓</span><span class="tx"><button type="button" class="t1 glink" data-a="goal" data-id="${esc(t.goal_id)}">${esc(t.text)}</button>${didLine(t.did)}</span>${badge("Auto", "green")}${t.xp ? `<span class="xp hud ${t.xp < 0 ? "neg" : ""}">${xpText(t.xp)}</span>` : ""}</div>`;
  const K = t.kind, gid = esc(t.goal_id || ""), done = t.done, miss = K === "challenge" && !done && t.missed.length, x = rowXp(t);
  const box = (c, extra = "") => `<input type="checkbox" data-c="${c}" data-id="${t.id ?? gid}" ${extra} ${done ? "checked" : ""} aria-label="${esc(t.text)}">`;
  const hours = t.rate != null, typed = parseValue(S.ui.vals[t.goal_id] ?? "", t.fmt);
  let chk = box("task"), meta = "", mid = "";
  if (K === "challenge") {
    chk = box("tickrow", `data-p="${t.period}"`);
    meta = miss ? `Streak ${t.streak} / ${t.count}` : `${t.unit[0].toUpperCase() + t.unit.slice(1)} ${done ? t.streak : t.streak + 1} / ${t.count}`;
    mid = miss ? badge(missedLabel(t), "red") + `<button type="button" class="btn l primary hud" data-a="decide" data-id="${gid}" data-k="missed">Decide</button>` : badge("Challenge", "gold");
  } else if (K === "value") {
    const m = { fmt: t.fmt, unit: t.unit };
    chk = box("value", done || Number.isFinite(typed) ? "" : "disabled");
    meta = done ? fmtVal(t.value, m) : `Due ${t.due === todayStr() ? "today" : ddmm(t.due)}${t.last ? ` · last ${fmtVal(t.last.value, m)}, ${ddmm(t.last.day)}` : ""}`;
    mid = (t.late ? badge("Late", "red") : "") + badge("Check-in") + (done ? "" : `<label class="unit"><input id="val-${gid}" class="field l num" inputmode="decimal" autocomplete="off" data-i="val" data-id="${gid}" aria-label="Current value" placeholder="${t.fmt === "time" ? "mm:ss" : ""}" value="${esc(S.ui.vals[t.goal_id] ?? "")}">${t.fmt === "eur" ? "€" : esc(t.unit)}</label>`);
  } else if (K === "step") {
    chk = box("step", `data-i="${t.index}"`);
    meta = [t.goal ? esc(t.goal) : "", t.due ? `due ${ddmm(t.due)}` : ""].filter(Boolean).join(" · ");
    mid = t.late && !done ? badge("Late", "red") : "";
  } else if (t.by_steps) {      // ticked only by the Leetcode tracker
    chk = box("task", "disabled");
    meta = [esc(t.step), done ? "" : plural(t.steps, "step")].filter(Boolean).join(" · ");
  } else if (hours) {
    meta = [K === "todo" ? esc(t.goal) : esc(t.step), done ? hm(60 * t.hours) : `${num1(t.left)} h left`].filter(Boolean).join(" · ");
    mid = done ? "" : `<label class="unit"><input id="wh-${t.id}" class="field l num" inputmode="decimal" autocomplete="off" data-i="worked" data-id="${t.id}" aria-label="Hours worked" placeholder="${num1(t.planned || 0)}" value="${esc(S.ui.worked[t.id] ?? "")}">h</label>`;
  } else {
    meta = `${t.time ? `<b>${t.time}</b> · ` : ""}${t.goal ? esc(t.goal) : "Todo"}${t.late && !done ? ` · ${dLabel(t.day)}` : ""}`;
    mid = done || t.goal_id ? "" : `<button type="button" class="btn l primary hud" data-a="elab" data-id="${t.id}">Elabora</button>`;
  }
  const name = t.goal_id ? `<button type="button" class="t1 glink" data-a="goal" data-id="${gid}">${esc(t.text)}</button>` : `<span class="t1">${esc(t.text)}</span>`;
  const plain = K === "todo" && !hours;
  return `<div class="task ${done ? "done" : ""} ${t.did ? "auto" : ""}">${chk}<span class="tx">${name}${t.did ? didLine(t.did) : `<span class="t2">${meta}</span>`}</span>${mid}${t.did || t.auto ? badge("Auto", "green") : ""}
    ${t.stats && !plain ? badge(t.stats, "ice") : ""}${plain ? "" : `<span class="xp hud ${x < 0 ? "neg" : ""}">${xpText(x)}</span>`}
    ${K === "todo" && !done ? `<button type="button" class="del" data-a="deltask" data-id="${t.id}" aria-label="Delete">×</button>` : ""}</div>`;
}

const rowOf = (id) => S.today && S.today.tasks.find((t) => String(t.id ?? t.goal_id) === String(id));
// typing hours or a value: only the XP of that row changes
function rowInput(el) {
  const t = rowOf(el.dataset.id); if (!t) return;
  (el.dataset.i === "val" ? S.ui.vals : S.ui.worked)[el.dataset.id] = el.value;
  const row = el.closest(".task"), xp = row.querySelector(".xp"), x = rowXp(t);
  if (xp) { xp.textContent = xpText(x); xp.classList.toggle("neg", x < 0); }
  if (t.kind === "value") row.querySelector("input[type=checkbox]").disabled = !Number.isFinite(parseValue(el.value, t.fmt));
}

// reading a day is a request to the AI: only from these buttons
function autoButtons(day) {
  const au = S.status.auto, at = au.days[day], busy = S.ui.autoBusy;
  const read = at ? `Read at ${at.slice(0, 10) === todayStr() ? at.slice(11, 16) : dtLabel(at)}` : "";
  return `<div class="autob">${read ? `<span class="muted2">${read}</span>` : ""}${au.questions ? `<button type="button" class="btn l gold hud" data-a="ask">${plural(au.questions, "question")}</button>` : ""}
    <button type="button" class="btn l primary hud" data-a="readday" data-day="${day}" ${busy ? "disabled" : ""}>${busy === day ? `<span class="spin"></span>` : ""}Read my day</button></div>`;
}

function todayView() {
  const T = S.today;
  if (!T) return loading();
  const d = pday(T.date), tasks = T.tasks, open = tasks.filter((t) => !t.done), closed = tasks.filter((t) => t.done), up = S.ui.doneOpen;
  return `<div class="page narrow">
    <div class="ghead"><div class="grow"><div class="kicker hud">${DFULL[(d.getDay() + 6) % 7]}, ${MF[d.getMonth()]} ${d.getDate()} · ${closed.length} of ${tasks.length} done</div>
      <h1 class="title hud glow">Quest info</h1></div>${autoButtons(T.date)}</div>
    <section class="win tasks">${T.halted.map((h) => decRow(h, PAUSE)).join("")}${open.length ? open.map(taskRow).join("") : T.halted.length ? "" : `<div class="empty">${tasks.length ? "All quests done." : "No quests today."}</div>`}</section>
    <form class="win add" data-f="todo"><input id="qa" name="text" class="field l" aria-label="Add a todo" placeholder="Add a todo" autocomplete="off" value="${esc(S.ui.qa)}">
      ${goalSelect("qg", S.ui.qg, "qg", "No goal")}${isPlanned(S.ui.qg) ? `<label class="unit"><input id="qh" class="field l num" inputmode="decimal" autocomplete="off" aria-label="Hours" placeholder="1" value="${esc(S.ui.qh || "")}">h</label>` : ""}
      <button class="btn l primary hud">Add</button></form>
    ${closed.length ? `<section class="win tasks"><button type="button" class="hud foldb" data-a="fold" aria-expanded="${up}"><span>Completed ${closed.length}</span><svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" ${up ? 'style="transform:rotate(180deg)"' : ""}><path d="M6 9l6 6 6-6"/></svg></button>${up ? closed.map(taskRow).join("") : ""}</section>` : ""}
  </div>`;
}
const loading = () => `<div class="page"><span class="muted"><span class="spin"></span>Loading…</span></div>`;

// the open goals a todo can be linked to; only the planned ones take hours
const openGoals = () => (S.goals ? S.goals.active.slice().sort((a, b) => a.name.localeCompare(b.name)) : []);
const isPlanned = (id) => openGoals().some((g) => g.id === id && g.type === "planned" && !g.count_of);
const goalSelect = (id, cur, c, none) => `<select id="${id}" class="field l" data-c="${c}" data-k="goal" aria-label="Goal"><option value="">${none}</option>${openGoals().map((g) => `<option value="${esc(g.id)}" ${cur === g.id ? "selected" : ""}>${esc(g.name)}</option>`).join("")}</select>`;

// ------------------------------------------------------------------ Week
function weekRow(t) {
  if (t.kind === "did") return `<div class="wtask done auto"><span class="r1"><span class="ck" aria-hidden="true">✓</span><button type="button" class="glink" data-a="goal" data-id="${esc(t.goal_id)}">${esc(t.text)}</button></span>${didLine(t.did)}
      ${t.xp ? `<span class="r2"><span></span><b class="hud">${xpText(t.xp)}</b></span>` : ""}</div>`;
  const K = t.kind, gid = esc(t.goal_id || ""), dis = t.off || t.by_steps ? "disabled" : "";
  const box = K === "value" || (t.id == null && K === "plan") ? "" : `<input type="checkbox" data-c="${K === "challenge" ? "tickrow" : K === "step" ? "step" : "task"}" data-id="${t.id ?? gid}" ${K === "challenge" ? `data-p="${t.period}"` : K === "step" ? `data-i="${t.index}"` : ""} ${t.done ? "checked" : ""} ${dis} aria-label="${esc(t.text)}">`;
  const sub = K === "plan" ? t.step : K === "todo" ? [t.time, t.goal].filter(Boolean).join(" · ") : K === "step" ? t.goal : K === "value" ? "Check-in" : `${cap(t.unit)} ${t.done && t.off == null ? t.streak : t.streak + 1} / ${t.count}`;
  return `<div class="wtask ${t.done ? "done" : ""} ${t.off ? "off" : ""} ${t.did ? "auto" : ""}"><span class="r1">${box}${t.goal_id ? `<button type="button" class="glink" data-a="goal" data-id="${gid}">${esc(t.text)}</button>` : `<span>${esc(t.text)}</span>`}</span>
      ${t.did ? didLine(t.did) : sub ? `<span class="ws">${esc(sub)}</span>` : ""}${t.auto ? badge("Auto", "green") : ""}
      ${t.hours || t.xp > 0 ? `<span class="r2"><span>${t.hours && !t.did ? num1(t.hours) + " h" : t.steps ? plural(t.steps, "step") : ""}</span><b class="hud">${t.xp > 0 ? "+" + fmtN(t.xp) + " XP" : ""}</b></span>` : ""}</div>`;
}

function weekView() {
  const W = S.week;
  if (!W) return loading();
  const start = pday(W.start), end = pday(W.end);
  const first = new Date(start.getFullYear(), start.getMonth(), 1);
  const wom = Math.ceil((start.getDate() + ((first.getDay() + 6) % 7)) / 7);
  const nDone = W.days.reduce((a, d) => a + d.tasks.filter((t) => t.done).length, 0);
  const today = todayStr();
  const days = W.days.map((d) => `<div class="win day ${d.date === today ? "today" : ""}"><span class="dn hud">${dLabel(d.date)}${d.date <= today ? `<button type="button" class="rd ${S.status.auto.days[d.date] ? "ok" : ""}" data-a="readday" data-day="${d.date}" ${S.ui.autoBusy ? "disabled" : ""} aria-label="Read ${dLabel(d.date)}" title="${S.status.auto.days[d.date] ? "Read again" : "Read my day"}">${S.ui.autoBusy === d.date ? '<span class="spin"></span>' : REDO}</button>` : ""}</span>
    ${d.tasks.map(weekRow).join("")}</div>`).join("");
  const miles = S.ui.milesOpen
    ? `<section class="miles" aria-label="Weekly milestones"><div class="hd"><span class="hud">Milestones</span><button type="button" class="x" data-a="miles" aria-label="Collapse milestones">›</button></div>
      ${W.milestones.length ? W.milestones.map((m) => `<div class="mile ${m.done ? "done" : ""}">${m.check != null ? `<input type="checkbox" data-c="step" data-id="${esc(m.goal_id)}" data-i="${m.check}" ${m.done ? "checked" : ""} aria-label="${esc(m.text)}">` : `<i class="mk2" aria-hidden="true">${m.done ? "✓" : ""}</i>`}<span><span class="a">${esc(m.text)}</span><button type="button" class="b glink" data-a="goal" data-id="${esc(m.goal_id)}">${esc(m.goal)}</button>${m.step ? `<span class="c">${esc(m.step)}</span>` : ""}</span></div>`).join("") : `<div class="empty" style="color:var(--gold3)">—</div>`}</section>`
    : `<button type="button" class="milesrail hud" data-a="miles" aria-label="Open milestones"><span class="ar">‹ </span>Milestones</button>`;
  return `<div class="page">
    <div style="display:flex;align-items:flex-end;gap:12px;flex-wrap:wrap"><div class="grow"><div class="kicker hud">${MF[start.getMonth()]} · week ${wom} · ${nDone} tasks done</div>
      <h1 class="title hud">${MS[start.getMonth()]} ${start.getDate()} – ${start.getMonth() !== end.getMonth() ? MS[end.getMonth()] + " " : ""}${end.getDate()}</h1></div>
      ${S.status.auto.questions ? `<button type="button" class="btn small gold hud" data-a="ask">${plural(S.status.auto.questions, "question")}</button>` : ""}
      <div class="wnav"><button class="btn small" data-a="wk" data-d="-7" aria-label="Previous week">‹</button><button class="btn small hud" data-a="wk" data-d="0">This week</button><button class="btn small" data-a="wk" data-d="7" aria-label="Next week">›</button></div></div>
    <div class="wkwrap"><div class="weekgrid ${S.ui.milesOpen ? "" : "closed"}">${days}${miles}</div></div>
  </div>`;
}

// ------------------------------------------------------------------ Calendar
const CKIND = { deadline: ["Deadline", "gold"], step: ["Milestone", "ice"], start: ["Starts", "n"], todo: ["Event", "green"], checkin: ["Check-in", "n"] };
const moveMonth = (m, d) => iso(new Date(+m.slice(0, 4), +m.slice(5, 7) - 1 + d, 1)).slice(0, 7);
const monthName = (m) => `${MF[+m.slice(5, 7) - 1]} ${m.slice(0, 4)}`;
// the days of the weeks a month touches
function monthDays(m) {
  const a = mondayOf(pday(m + "-01")), last = new Date(+m.slice(0, 4), +m.slice(5, 7), 0), out = [];
  for (let d = a; d <= last || out.length % 7; d = addDays(d, 1)) out.push(iso(d));
  return out;
}
const eventsOf = (day) => S.cal.filter((e) => e.day === day);

// the tasks of the plan of a day, from its week: the events are already above them
function dayTasks(day) {
  const m = iso(mondayOf(pday(day)));
  if (!S.dayW) S.dayW = {};
  if (!(m in S.dayW)) {
    S.dayW[m] = null;
    api("GET", `/api/week?start=${m}`).then((w) => { S.dayW[m] = w; render(); }).catch(() => { S.dayW[m] = { days: [] }; render(); });
  }
  const w = S.dayW[m], d = w && w.days.find((x) => x.date === day), ts = d ? d.tasks.filter((t) => !["todo", "step", "value"].includes(t.kind)) : [];
  return !w ? `<div class="empty">…</div>` : `<div class="mday hud cdsub">Tasks</div>` + (ts.length ? ts.map(weekRow).join("") : `<div class="empty">—</div>`);
}

// an event: in a cell of the month (chip) or in the list of a day (row)
const evOpen = (e) => (e.kind === "todo" ? `data-a="evedit" data-id="${e.id}"` : `data-a="goal" data-id="${esc(e.goal_id)}"`);
function evRow(e) {
  const box = e.kind === "todo" ? `<input type="checkbox" data-c="task" data-id="${e.id}" ${e.done ? "checked" : ""} aria-label="${esc(e.text)}">` : e.kind === "step" ? `<input type="checkbox" data-c="step" data-id="${esc(e.goal_id)}" data-i="${e.index}" ${e.done ? "checked" : ""} aria-label="${esc(e.text)}">` : `<i class="cdot ${e.kind}"></i>`;
  const sub = [e.time, CKIND[e.kind][0], e.goal !== e.text ? esc(e.goal) : ""].filter(Boolean).join(" · ");
  return `<div class="cev ${e.done ? "done" : ""}">${box}<span class="tx"><button type="button" class="t1 glink" ${evOpen(e)}>${esc(e.text)}</button><span class="t2">${sub}</span></span></div>`;
}

function calView() {
  const today = todayStr(), sel = S.ui.cday || today, m = S.ui.cmonth || sel.slice(0, 7), d = pday(sel), mine = eventsOf(sel);
  const cells = monthDays(m).map((day) => {
    const es = eventsOf(day), n = es.length > 4 ? 3 : 4;
    return `<div class="cd ${day.slice(0, 7) !== m ? "out" : ""} ${day === today ? "today" : ""} ${day === sel ? "sel" : ""}" data-a="cday" data-day="${day}">
      <button type="button" class="cdn1 hud" data-a="cday" data-day="${day}" aria-pressed="${day === sel}" aria-label="${dLabel(day)} ${MF[+day.slice(5, 7) - 1]}, ${plural(es.length, "event")}">${+day.slice(8) === 1 ? MS[+day.slice(5, 7) - 1] + " " : ""}${+day.slice(8)}</button>
      ${es.slice(0, n).map((e) => `<button type="button" class="ce ${e.kind} ${e.done ? "done" : ""} ${e.time ? "timed" : ""}" ${evOpen(e)} title="${esc(e.text)}">${e.time ? `<i>${e.time}</i> ` : ""}${esc(e.text)}</button>`).join("")}${es.length > n ? `<span class="cmore">+${es.length - n}</span>` : ""}</div>`;
  }).join("");
  return `<div class="page calpage">
    <div class="gcbar"><button type="button" class="btn small hud" data-a="cmonth" data-d="0">Today</button><button type="button" class="pgx" data-a="cmonth" data-d="-1" aria-label="Previous month">‹</button><button type="button" class="pgx" data-a="cmonth" data-d="1" aria-label="Next month">›</button>
      <h1 class="title hud grow">${monthName(m)}</h1><button type="button" class="btn l primary hud" data-a="evadd">+ Event</button></div>
    <div class="gcrow"><section class="win calw"><div class="cdn">${DN.map((x) => `<span class="hud">${x}</span>`).join("")}</div><div class="cgrid">${cells}</div></section>
      <section class="win cday" id="cday"><h2 class="hud">${DFULL[(d.getDay() + 6) % 7]} ${d.getDate()} ${MF[d.getMonth()]}</h2>${mine.length ? mine.map(evRow).join("") : `<div class="empty">—</div>`}${dayTasks(sel)}</section></div></div>`;
}

// the month in the status panel: a day picked shows its events here
function miniCal() {
  const today = todayStr(), sel = S.ui.mday || today, m = S.ui.mmonth || sel.slice(0, 7), has = {}, d = pday(sel), mine = eventsOf(sel);
  S.cal.filter((e) => e.kind !== "checkin" && !e.done).forEach((e) => { if (!has[e.day] || e.kind === "deadline") has[e.day] = e.kind; });
  return `<div class="mcal"><div class="mch"><span class="hud mct">${monthName(m)}</span><button type="button" class="pgx" data-a="mmonth" data-d="-1" aria-label="Previous month">‹</button><button type="button" class="pgx" data-a="mmonth" data-d="1" aria-label="Next month">›</button></div>
    <div class="mcg">${DN.map((x) => `<span>${x[0]}</span>`).join("")}${monthDays(m).map((x) => `<button type="button" class="${x.slice(0, 7) !== m ? "out" : ""} ${x === today ? "today" : ""} ${x === sel ? "sel" : ""} ${has[x] || ""}" data-a="mday" data-day="${x}" aria-pressed="${x === sel}" aria-label="${dLabel(x)} ${MF[+x.slice(5, 7) - 1]}${has[x] ? ", with events" : ""}">${+x.slice(8)}</button>`).join("")}</div>
    <div class="mday hud">${DFULL[(d.getDay() + 6) % 7]} ${d.getDate()} ${MF[d.getMonth()]}</div>${mine.length ? mine.map(evRow).join("") : `<div class="empty">—</div>`}${dayTasks(sel)}</div>`;
}

// ------------------------------------------------------------------ Roadmap
function roadRange() {
  const R = S.road, a = pday(R.months[0] + "-01");
  const lm = R.months[R.months.length - 1], b = new Date(+lm.slice(0, 4), +lm.slice(5, 7), 1);
  return { a, b, days: Math.round((b - a) / 864e5) };
}
const posPct = (rg, d) => (100 * (Math.round((pday(d) - rg.a) / 864e5)) / rg.days);

function roadView() {
  const R = S.road;
  if (!R) return loading();
  if (!R.months.length) return `<div class="page"><div class="empty">No season.</div></div>`;
  const seg = `<div class="seg l" role="group" aria-label="View">${[["gantt", "Gantt"], ["pert", "Pert"]].map(([k, l]) => `<button type="button" class="hud ${S.ui.rview === k ? "on" : ""}" aria-pressed="${S.ui.rview === k}" data-a="rview" data-k="${k}">${l}</button>`).join("")}</div>`;
  const head = `<div class="ghead"><div class="grow">${R.difficulty ? `<div class="kicker hud">${MODES[R.difficulty].name}</div>` : ""}<h1 class="title hud">Season roadmap</h1></div>${seg}</div>`;
  if (S.ui.rview === "pert") return `<div class="page wide">${head}${pertView(R)}</div>`;
  const rg = roadRange();
  const curM = todayStr().slice(0, 7);
  if (!S.ui.months) { const i = Math.max(0, R.months.indexOf(curM)); S.ui.months = [i]; S.ui.mAnchor = i; }
  const msel = S.ui.months.slice().sort((x, y) => x - y), gsel = S.ui.gsel;
  const mDays = R.months.map((m) => new Date(+m.slice(0, 4), +m.slice(5, 7), 0).getDate());
  const cols = `grid-template-columns:${mDays.map((d) => d + "fr").join(" ")}`;
  const mlines = R.months.map((m) => `<span class="mline" style="left:${posPct(rg, m + "-01")}%"></span>`).join("");
  const nowL = posPct(rg, todayStr());
  const rows = R.rows.map((r) => {
    const sel = gsel.includes(r.id);
    const left = Math.max(0, posPct(rg, r.start)), right = Math.min(100, posPct(rg, iso(addDays(pday(r.end), 1))));
    const cls = ["bar", sel ? "sel" : "", gsel.length && !sel ? "dim" : ""].join(" ");
    const lane = r.steps.map((st) => `<span class="due ${st.done ? "ok" : ""} ${gsel.length && !sel ? "dim" : ""}" style="left:${Math.max(0, Math.min(100, posPct(rg, st.due)))}%" data-tip="${esc(`<b>${esc(st.text)}</b><br>${ddmm(st.due)}`)}"></span>`).join("");
    return `<div class="grow-row"><button type="button" class="gname glink" data-a="goal" data-id="${esc(r.id)}" title="${esc(r.name)}"><b class="hud">${r.priority}</b>${esc(r.name)}</button>
      <div class="track ${lane ? "lane" : ""}">${mlines}${nowL >= 0 && nowL <= 100 ? `<span class="now" style="left:${nowL}%"></span>` : ""}${lane}
        <div class="${cls}" data-bar="${esc(r.id)}" data-mv="${r.move ? 1 : ""}" data-st="${r.stretch ? 1 : ""}" data-s="${r.start}" data-e="${r.end}" style="left:${left}%;width:${Math.max(0.8, right - left)}%" title="${esc(r.name)} · ${ddmm(r.start)} → ${ddmm(r.end)}">
          <span class="fill" style="width:${(r.done ? 100 : 100 * r.pct).toFixed(1)}%"></span><span class="pc ${r.done || r.pct >= 0.12 ? "" : "lo"}">${r.done ? 100 : Math.round(100 * r.pct)}%</span></div></div></div>`;
  }).join("");
  // the plan below: what each goal reaches in the selected months, filtered by the selected goals
  const vis = (m) => !gsel.length || gsel.includes(m.goal_id);
  let cards = [];
  if (S.ui.view === "week") {
    msel.forEach((mi) => {
      const mo = R.months[mi];
      (R.weeks[mo] || []).forEach((w, k) => {
        const items = R.milestones.filter((m) => m.week === w && vis(m)).map((m) => ({ ...m, h: m.check == null && ((R.hours || {})[w] || {})[m.goal_id] }));
        const tot = Object.entries((R.hours || {})[w] || {}).reduce((a, [gid, h]) => a + (vis({ goal_id: gid }) ? h : 0), 0);
        cards.push({ title: `Week ${k + 1}`, sub: `${MS[+mo.slice(5, 7) - 1]} ${pday(w).getDate()}${tot ? ` · ${Math.round(tot)} h` : ""}`, items });
      });
    });
  } else {
    cards = msel.map((mi) => {
      const mo = R.months[mi];
      // in a month only the last point of each goal, and every dated step
      const ms = R.milestones.filter((m) => m.month === mo && vis(m)), hours = (R.month_hours || {})[mo] || {}, last = {};
      ms.forEach((m) => { if (m.check == null) last[m.goal_id] = m.id; });
      const items = ms.filter((m) => m.check != null || last[m.goal_id] === m.id).map((m) => ({ ...m, h: m.check == null && hours[m.goal_id] }));
      const tot = Object.entries(hours).reduce((a, [gid, h]) => a + (vis({ goal_id: gid }) ? h : 0), 0);
      return { title: `${MF[+mo.slice(5, 7) - 1]} ${mo.slice(0, 4)}`, sub: tot ? `${Math.round(tot)} h` : "", items };
    });
  }
  const title = msel.length === 1 ? `${MF[+R.months[msel[0]].slice(5, 7) - 1]} ${R.months[msel[0]].slice(0, 4)}`
    : `${MS[+R.months[msel[0]].slice(5, 7) - 1]} – ${MF[+R.months[msel[msel.length - 1]].slice(5, 7) - 1]} ${R.months[msel[msel.length - 1]].slice(0, 4)}`;
  const names = Object.fromEntries(R.rows.map((r) => [r.id, r.name]));
  return `<div class="page wide">${head}
    <section class="win gantt">
      <div class="grow-row head"><span class="hud kicker">Goal</span><div class="months" style="${cols}">${R.months.map((m, i) => `<button type="button" class="mbtn hud ${msel.includes(i) ? "on" : ""}" data-a="month" data-i="${i}">${MS[+m.slice(5, 7) - 1]}</button>`).join("")}</div></div>
      ${rows || `<div class="empty">—</div>`}
    </section>
    <section id="plan" style="display:flex;flex-direction:column;gap:12px">
      <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap"><h2 class="sub hud">${title}</h2>
        <span style="font-size:12px;color:var(--muted2)">${gsel.length ? "only: " + gsel.map((id) => esc(names[id] || id)).join(", ") : "all goals"}</span>
        <div class="grow"></div>
        <div class="seg" role="group" aria-label="View">${[["week", "Week"], ["month", "Month"]].map(([k, l]) => `<button type="button" class="hud ${S.ui.view === k ? "on" : ""}" data-a="view" data-k="${k}">${l}</button>`).join("")}</div></div>
      <div class="cards">${cards.map((c) => `<div class="win card"><div class="ch"><b class="hud">${esc(c.title)}</b><span class="kicker">${esc(c.sub)}</span></div>
        ${c.items.length ? c.items.map((it) => `<div class="mi ${it.done ? "done" : ""}"><span>${esc(it.text)}</span><br><small><button type="button" class="glink" data-a="goal" data-id="${esc(it.goal_id)}">${esc(it.goal)}</button>${it.h ? ` · ${num1(it.h)} h` : ""}</small></div>`).join("") : `<div class="empty">—</div>`}</div>`).join("")}</div>
    </section></div>`;
}

// gantt bars: drag the middle to move the goal, an end to change that date; click to filter
let drag = null;
// the part of the bar under the pointer: "s" start, "e" end, "m" the whole bar, "" nothing to change
function barPart(bar, x) {
  const r = bar.getBoundingClientRect(), mv = !!bar.dataset.mv, st = !!bar.dataset.st, edge = Math.min(12, r.width / 3);
  if (st && x >= r.right - edge) return "e";
  if (mv && st && x <= r.left + edge) return "s";
  return mv ? "m" : "";
}
function barDown(e) {
  const bar = e.target.closest("[data-bar]");
  if (!bar || e.button > 0) return;
  drag = { bar, id: bar.dataset.bar, part: barPart(bar, e.clientX), x0: e.clientX, w: bar.parentElement.getBoundingClientRect().width, rg: roadRange(), moved: false };
  bar.setPointerCapture(e.pointerId);
}
function barMove(e) {
  if (!drag) {
    const bar = e.target.closest && e.target.closest("[data-bar]");
    if (bar) bar.style.cursor = { s: "ew-resize", e: "ew-resize", m: "grab", "": "pointer" }[barPart(bar, e.clientX)];
    return;
  }
  const dx = e.clientX - drag.x0;
  if (!drag.part || (!drag.moved && Math.abs(dx) <= 4)) return;
  drag.moved = true;
  const row = S.road.rows.find((x) => x.id === drag.id), today = todayStr(), last = iso(addDays(drag.rg.b, -1));
  const by = (d, n) => iso(addDays(pday(d), n)), lo = (p, q) => (p < q ? p : q), hi = (p, q) => (p > q ? p : q);
  let dd = Math.round(dx / drag.w * drag.rg.days), s = row.start, en = row.to || row.end;
  if (drag.part === "m") { dd = Math.max(dd, Math.min(0, daysBetween(s, today))); dd = Math.min(dd, daysBetween(s, last)); s = by(s, dd); en = by(en, dd); }
  else if (drag.part === "s") s = lo(hi(by(s, dd), lo(s, today)), lo(en, last));
  else en = lo(hi(by(row.end, dd), hi(s, today)), last);
  drag.ns = s; drag.ne = en;
  const left = posPct(drag.rg, s), right = Math.min(100, posPct(drag.rg, by(en, 1)));
  drag.bar.style.left = left + "%"; drag.bar.style.width = Math.max(0.8, right - left) + "%";
  drag.bar.classList.add("dragging");
  const from = hi(s, today), week = row.left ? Math.round(row.left / Math.max(1, (daysBetween(from, en) + 1) / 7)) : 0;
  drag.bar.title = "";
  tipAt(`<b>${ddmm(s)} → ${ddmm(en)}</b>${row.left ? `<br>${week || "< 1"} ${row.unit || "h"} a week` : ""}`, e.clientX, e.clientY);
}
async function barUp(e) {
  if (!drag) return;
  const d = drag; drag = null; barUp.at = Date.now();
  if (!d.moved) return barClick(d.id, e);
  hideTip();
  const row = S.road.rows.find((x) => x.id === d.id), end = row.to || row.end;
  if (d.ns === row.start && d.ne === end) return render();
  const body = {};
  if (row.move && (d.part !== "e" || row.type === "planned")) body.not_before = d.ns;
  if (row.type === "planned") body.end_by = row.to || d.part === "e" ? d.ne : null;
  else if (row.type !== "challenge" && d.ne !== end) body.deadline = d.ne;
  await change(null, () => api("PATCH", gurl(d.id), body), `${row.name} · ${ddmm(d.ns)} → ${ddmm(d.ne)}`, undoGoal(d.id));
}
// the browser took the gesture: nothing changes
function barCancel() { if (!drag) return; drag = null; hideTip(); render(); }
function barClick(id, e) {
  const R = S.road, order = R.rows.map((r) => r.id), gsel = S.ui.gsel, sel = gsel.includes(id);
  let n;
  if (e.ctrlKey || e.metaKey) n = sel ? gsel.filter((x) => x !== id) : gsel.concat([id]);
  else if (e.shiftKey && S.ui.gAnchor) { const a = order.indexOf(S.ui.gAnchor), b = order.indexOf(id); n = order.slice(Math.min(a, b), Math.max(a, b) + 1); }
  else n = gsel.length === 1 && sel ? [] : [id];
  S.ui.gsel = n;
  if (!e.shiftKey) S.ui.gAnchor = id;
  const row = R.rows.find((r) => r.id === id);
  if (n.length && row) {
    const months = R.months, ms = S.ui.months || [];
    const inRange = ms.some((i) => months[i] >= row.start.slice(0, 7) && months[i] <= row.end.slice(0, 7));
    if (!inRange) { let i = months.indexOf(row.start.slice(0, 7)); if (i < 0) i = 0; S.ui.months = [i]; S.ui.mAnchor = i; }
  }
  render();
  if (n.length) setTimeout(() => { const el = document.getElementById("plan"); if (el) el.scrollIntoView({ behavior: "smooth", block: "start" }); }, 30);
}

// ------------------------------------------------------------------ Status
function radar(M) {
  const CX = 220, CY = 205, RR = 140, NS = STATS.length;
  const st = Object.fromEntries(M.stats.map((s) => [s.id, s]));
  const pt = (i, r) => { const a = (-90 + 360 * i / NS) * Math.PI / 180; return [CX + r * Math.cos(a), CY + r * Math.sin(a)]; };
  const poly = (fn) => STATS.map((s, i) => pt(i, fn(s)).map((v) => v.toFixed(1)).join(",")).join(" ");
  const frac = (s) => st[s].max ? Math.max(0.03, st[s].xp / st[s].max) : 0;
  const rings = [0.25, 0.5, 0.75, 1].map((f) => `<polygon points="${poly(() => RR * f)}" fill="none" stroke="rgba(79,195,255,0.22)" stroke-width="1"/>`).join("");
  const p1 = (q) => q.map((v) => v.toFixed(1)).join(",");
  const branches = STATS.map((s, i) => {
    const e = pt(i, RR), q = pt(i, RR * frac(s)), hit = [-0.5, 0, 0.5].map((k) => p1(pt(i + k, RR * 1.35))).join(" ");
    const l = pt(i, RR + 24), anchor = l[0] > CX + 8 ? "start" : l[0] < CX - 8 ? "end" : "middle";
    const y = l[1] + (l[1] < CY - 20 ? -2 : l[1] > CY + 20 ? 14 : 5);
    const tip = `<b>${st[s].name}</b> ${st[s].v} / ${st[s].cap}<br>${st[s].max ? `${fmtN(st[s].xp)} / ${fmtN(st[s].max)} XP` : "No goals"}`;
    return `<g class="branch" data-tip="${esc(tip)}"><polygon class="hit" points="${CX},${CY} ${hit}"/><line x1="${CX}" y1="${CY}" x2="${e[0].toFixed(1)}" y2="${e[1].toFixed(1)}"/><line class="val" x1="${CX}" y1="${CY}" x2="${q[0].toFixed(1)}" y2="${q[1].toFixed(1)}"/><circle cx="${q[0].toFixed(1)}" cy="${q[1].toFixed(1)}" r="4"/><text x="${l[0].toFixed(1)}" y="${y.toFixed(1)}" text-anchor="${anchor}" font-family="Rajdhani, sans-serif" font-weight="700" font-size="17" fill="#fff">${keyOf(s)} <tspan fill="#7FD4FF">${st[s].v}</tspan><tspan fill="#5E7299" font-size="13"> /${st[s].cap}</tspan></text></g>`;
  }).join("");
  return `<svg class="radar" viewBox="0 0 440 400" width="100%" height="390" role="img" aria-label="Stats radar: ${STATS.map((s) => `${keyOf(s)} ${st[s].v} of ${st[s].cap}`).join(", ")}">
    <defs><radialGradient id="rg" cx="50%" cy="50%" r="50%"><stop offset="0%" stop-color="#BDF0FF" stop-opacity="0.55"/><stop offset="100%" stop-color="#1E6BFF" stop-opacity="0.25"/></radialGradient></defs>
    ${rings}<polygon class="area" points="${poly((s) => RR * frac(s))}" fill="url(#rg)" stroke="#BDF0FF" stroke-width="2"/>${branches}</svg>`;
}

// XP still missing to a rank of the class, over the stats of the class
function rankTip(c, i, M) {
  const own = M.stats.filter((s) => c.stats.includes(s.id)), sum = (k) => own.reduce((a, s) => a + s[k], 0);
  const left = Math.ceil(sum("max") * RANK_AT[i] / 100 - sum("xp"));
  return `<b>${ROMAN[i]} · ${esc(c.ranks[i])}</b><br>${RANK_AT[i]}% of ${c.keys.join(" + ")}<br>${left > 0 ? `${fmtN(left)} XP to go` : "Reached"}`;
}

function statusView() {
  const M = S.ui.hold || S.status, c = M.cls;
  const fl = (s) => (S.ui.flash[s] ? "flash" : "");
  const rows = M.stats.slice().sort((a, b) => b.cap - a.cap).map((s) => `<div class="srow">${svgIcon(s.id, 22)}<span class="k hud">${s.key}</span><span class="n">${s.name}</span>
    <div class="sbar"><div style="width:${(s.max ? 100 * s.xp / s.max : 0).toFixed(1)}%"></div></div>
    <span class="sval hud"><span class="${fl(s.id)}">${s.v}</span> <small>/ ${s.cap}</small></span></div>`).join("");
  let cls = "";
  if (c) {
    const [k1, k2] = Object.keys(c.caps);
    const why = c.pure ? `Main stat: ${k1}${k2 ? ` (max ${c.caps[k1]}, at least double ${k2}, max ${c.caps[k2]})` : ""}`
      : `Main stats: ${k1} and ${k2} (max ${c.caps[k1]} and ${c.caps[k2]}, less than double)`;
    const next = c.rank < 4 ? `Rank ${ROMAN[c.rank + 1]} · ${c.ranks[c.rank + 1]} at ${RANK_AT[c.rank + 1]}% · now ${(c.f * 100).toFixed(1)}%` : "Max rank";
    cls = `<section class="win box"><span class="boxt hud">[ Class ]</span><div class="clsname hud">${esc(c.name)}</div>
      <div style="font-size:13px;color:var(--muted2)">${why}</div>
      <div class="rankbar"><div style="width:${Math.min(100, c.f * 100).toFixed(1)}%"></div>${[1, 2, 3].map((i) => `<i style="left:${RANK_AT[i]}%" data-tip="${esc(rankTip(c, i, M))}"></i>`).join("")}</div>
      <div style="font-size:12px;color:var(--muted2)">${next}</div>
      <ol class="ranks">${c.ranks.map((r, i) => `<li class="${i === c.rank ? "cur" : i < c.rank ? "past" : ""}">${ROMAN[i]} · ${esc(r)}${i ? ` (from ${RANK_AT[i]}%)` : ""}</li>`).join("")}</ol></section>`;
  }
  return `<div class="page"><div class="pg2">
    <section class="win box"><span class="boxt hud">[ Radar ]</span>${radar(M)}</section>
    <section class="win box"><div style="display:flex;justify-content:space-between;align-items:baseline"><span class="boxt hud">[ Status ]</span><span class="kicker">${fmtN(M.tot)} / ${fmtN(M.tot_max)} season XP</span></div>
      <div class="facts"><div><div class="l hud">Name</div><div class="v hud">${esc(M.name)}</div></div>
        <div><div class="l hud">Level</div><div class="v hud">${M.level} <small>/ ${M.lmax}</small></div></div>
        ${c ? `<div><div class="l hud">Class</div><div class="v hud">${esc(c.name)}</div></div><div><div class="l hud">Rank</div><div class="v hud">${c.roman} · ${esc(c.rank_name)}</div></div>` : ""}</div>
      <div style="display:flex;flex-direction:column;gap:10px">${rows}</div></section></div>${cls}</div>`;
}

// ------------------------------------------------------------------ Settings
function settingsView() {
  const N = S.note;
  if (!N) return loading();
  const I = S.ui.imp;
  let imp = "";
  if (S.ui.impBusy) imp = `<section class="win set"><span class="muted"><span class="spin"></span>${esc(S.ui.impBusy)}</span></section>`;
  else if (I) {
    const kinds = [["new", "new", I.new], ["changed", "changed", I.changed], ["removed", "removed", I.removed]].concat(I.skipped.length ? [["skipped", "skipped", I.skipped]] : []);
    const list = (kinds.find((k) => k[0] === S.ui.impKind) || kinds[0])[2];
    imp = `<section class="win set imp" role="dialog" aria-label="Import preview">
      <span class="wt hud">[ Warning ] ${I.new_season ? `New season ${I.season}: level back to 1, history kept` : "Import the note into the database?"}</span>
      <div class="kinds">${kinds.map(([k, l, arr]) => `<button type="button" class="${S.ui.impKind === k ? "on" : ""}" data-a="impk" data-k="${k}"><b class="hud">${arr.length}</b><span>${l}</span></button>`).join("")}</div>
      <div style="display:flex;flex-direction:column;gap:6px">${list.length ? list.map((r) => `<div class="irow"><b>${esc(r.name)}</b> · <span>${esc(r.text)}</span></div>`).join("") : `<div class="empty">—</div>`}</div>
      <div class="effect"><b class="hud">Effect on your character</b><br>${esc(I.effect.text)}</div>
      ${I.warning ? `<div class="tbd">${esc(I.warning)}</div>` : ""}
      <div style="font-size:12px;color:var(--gold)">A backup is created before the import.</div>
      <label class="check"><input type="checkbox" data-c="impok" ${S.ui.impOk ? "checked" : ""}>I have reviewed the changes</label>
      ${S.ui.impErr ? `<div class="err">${esc(S.ui.impErr)}</div>` : ""}
      <div class="right"><button type="button" class="btn" data-a="impcancel">Cancel</button><button type="button" class="btn primary hud" data-a="impapply" ${S.ui.impOk ? "" : "disabled"}>Back up and import</button></div></section>`;
  } else if (S.ui.impErr) imp = `<div class="err">${esc(S.ui.impErr)}</div>`;
  const push = "serviceWorker" in navigator && "PushManager" in window;
  return `<div class="page mid"><h1 class="title hud">Settings</h1>
    <section class="win set"><span class="st hud">Goals note</span>
      <input class="field" readonly value="${esc(N.path)}" aria-label="Note path" style="font-size:12px">
      <div class="meta"><span>${N.exists ? `Note modified ${dtLabel(N.modified)}` : "Note not found"}</span><span>· Last import ${dtLabel(N.last_import)}</span><span>· Last database change ${dtLabel(N.last_change)}</span>
        <div class="grow"></div><button type="button" class="btn primary hud" data-a="impstart" ${N.exists && !S.ui.impBusy ? "" : "disabled"}>Import from note…</button></div></section>
    ${imp}
    ${S.status.season ? `<section class="win set"><span class="st hud">Difficulty</span>
      <div class="meta">${S.status.difficulty ? `<span class="dset ${S.status.difficulty}">${dIcon(S.status.difficulty, 18)}<b class="hud">${MODES[S.status.difficulty].name}</b></span><span>· ${MODES[S.status.difficulty].tasks} tasks a day · ${MODES[S.status.difficulty].wh} h a week</span>` : `<span>Not chosen</span>`}
        <div class="grow"></div><button type="button" class="btn small hud" data-a="diff">${S.status.difficulty ? "Change…" : "Choose…"}</button></div></section>` : ""}
    <section class="win set"><div style="display:flex;align-items:center;gap:10px"><span class="st hud grow">Backup</span><button type="button" class="btn small hud" data-a="backup">Back up now</button></div>
      <div class="meta">Daily at ${esc(N.backup_at)} · keeps the last ${N.keep} · one more before every import</div>
      <div class="blist">${N.backups.slice(0, 12).map((b) => `<div><span class="grow">${dtLabel(b.at)} · ${esc(b.label)}</span><button type="button" class="btn small" data-a="restore" data-k="${esc(b.name)}">Restore</button></div>`).join("") || "—"}</div></section>
    <section class="win set"><span class="st hud">Assistant</span>
      <div class="seg" role="group" aria-label="Assistant" style="align-self:flex-start">${N.ai.map((p) => `<button type="button" class="hud ${p.on ? "on" : ""}" aria-pressed="${p.on}" data-a="aiset" data-k="${p.id}" ${p.why ? "disabled" : ""}>${esc(p.name)}</button>`).join("")}</div>
      ${N.ai.filter((p) => p.why).map((p) => `<div class="meta">${esc(p.name)}: ${esc(p.why)}</div>`).join("")}</section>
    <section class="win set"><span class="st hud">Status panel</span>
      <div class="seg" role="group" aria-label="Status panel" style="align-self:flex-start">${[["side", "Sidebar"], ["card", "Card"]].map(([k, l]) => `<button type="button" class="hud ${S.ui.layout === k ? "on" : ""}" data-a="layout" data-k="${k}">${l}</button>`).join("")}</div></section>
    ${push ? `<section class="win set"><span class="st hud">Notifications</span><div class="right" style="justify-content:flex-start"><button type="button" class="btn small hud" data-a="pushon">Enable on this device</button><button type="button" class="btn small" data-a="pushtest">Send a test</button></div></section>` : ""}
    <section class="win set"><span class="st hud">Device</span><div><button type="button" class="btn small" data-a="logout">Log out</button></div></section>
  </div>`;
}

// ------------------------------------------------------------------ status panel
function panel() {
  if (!S.status.season) return "";
  const b = barNumbers(), M = b.M, L = S.ui.layout, c = M.cls;
  const fl = (s) => (S.ui.flash[s] ? "flash" : "");
  const lvFlash = S.ui.lvQueue.length ? "flash" : "";
  if (!S.ui.pgOpen) {
    return `<button type="button" class="win pgrail ${L}" data-a="pg" aria-label="Open the status panel"><span class="hud kicker">Lv</span><span class="hud ${lvFlash}" style="font-size:22px;font-weight:700;display:inline-block">${b.lvl}</span>
      <span id="xprail" class="railbar ${S.ui.glow ? "barglow" : ""}"><span style="${L === "side" ? "height" : "width"}:${b.pct};--w:${b.pct}"></span></span></button>`;
  }
  const gold = M.gold;
  return `<aside class="win pgside ${L}" aria-label="Status">
    <div class="ph"><span class="hud">[ Status ]</span><button type="button" class="pgx" data-a="pg" aria-label="Collapse panel">${L === "side" ? "›" : "–"}</button></div>
    <div class="who"><div><div class="nm hud">${esc(M.name)}</div><div class="cl hud">${c ? `${esc(c.name)} · ${c.roman} ${esc(c.rank_name)}` : ""}</div></div>
      <div style="text-align:right"><span class="hud kicker">Lv </span><span class="lv hud ${lvFlash}">${b.lvl}</span><span class="hud kicker"> / ${M.lmax}</span></div></div>
    <div style="display:flex;flex-direction:column;gap:5px"><div id="xpbar" class="xpbar ${S.ui.glow ? "barglow" : ""}"><div style="width:${b.pct}"></div></div><div class="xplabel">${xpLabel(b)}</div></div>
    <div class="mini">${M.stats.map((s) => `<div class="mrow" title="${s.name}: ${s.v} of ${s.cap}">${svgIcon(s.id, 18)}<span class="k hud">${s.key}</span>
      <div class="b"><div style="width:${(s.max ? 100 * s.xp / s.max : 0).toFixed(1)}%"></div></div>
      <span class="v hud"><span id="stat-${s.id}" class="${fl(s.id)}">${s.v}</span><small> /${s.cap}</small></span></div>`).join("")}</div>
    ${gold ? `<button type="button" class="goldbtn" data-a="gold" title="Edit net worth"><span class="a hud">Gold</span><span class="b hud">${gold.value == null ? "—" : "€" + fmtN(gold.value)}</span></button>` : ""}
    ${miniCal()}
  </aside>`;
}

// ------------------------------------------------------------------ assistant
const TAGS = { pending: "pending", approved: "done", rejected: "cancelled", failed: "failed", undone: "change undone" };
function pcard(p) {
  return `<div class="acard ${["rejected", "undone"].includes(p.status) ? "off" : ""}">
    <div class="ah"><b>${esc(p.title)}</b><span class="atag hud ${p.status}">${TAGS[p.status] || p.status}</span></div>
    <div class="asrc">${esc(p.source_label)} · ${dtLabel(p.created_at)}</div>
    ${p.summary ? `<div style="font-size:12px;color:var(--muted2);line-height:1.45">${esc(p.summary)}</div>` : ""}
    ${p.rows.map((r) => `<div class="arow"><span>${esc(r.what)}</span><span class="f">${esc(r.from)}</span><span class="muted">${r.from ? "→" : ""}</span><span class="t">${esc(r.to)}</span></div>`).join("")}
    ${p.error ? `<div class="err">${esc(p.error)}</div>` : ""}
    ${p.status === "pending" ? `<div style="display:flex;gap:8px"><button type="button" class="btn small" data-a="prop" data-k="reject" data-id="${p.id}">Reject</button><button type="button" class="btn small primary hud" data-a="prop" data-k="approve" data-id="${p.id}">Approve</button></div>` : ""}
    ${p.status === "approved" && p.can_undo ? `<div><button type="button" class="btn small" data-a="prop" data-k="undo" data-id="${p.id}">Undo change</button></div>` : ""}
  </div>`;
}

function assistant() {
  const pending = S.status.pending || 0;
  if (!S.ui.asst) {
    return `<button type="button" class="fab hud" data-a="asst">${SPARKLE} Assistant${pending ? `<span class="badge">${pending}</span>` : ""}</button>`;
  }
  const byId = Object.fromEntries(S.props.map((p) => [p.id, p]));
  let body = "";
  if (S.ui.atab === "chat") {
    body = S.chat.map((m) => {
      if (m.role === "user") return `<div class="msg-u">${esc(m.text)}</div>`;
      if (m.role === "assistant") return (m.calls && m.calls.length ? `<div class="msg-t">tools: ${m.calls.map((c) => `<code>${esc(c.name)}</code>`).join(" ")}</div>` : "") + (m.text ? `<div class="msg-a ${m.error ? "e" : ""}">${mdText(m.text)}</div>` : "");
      if (m.role === "tool" && m.result && m.result.proposal && byId[m.result.proposal]) return pcard(byId[m.result.proposal]);
      return "";
    }).join("") + (S.ui.sending ? `<div class="msg-a muted"><span class="spin"></span>…</div>` : "");
    if (!S.chat.length && !S.ui.sending) body = `<div class="empty">—</div>`;
  } else if (S.ui.atab === "prop") {
    const list = S.props.filter((p) => p.status === "pending");
    body = list.length ? list.map(pcard).join("") : `<div class="empty">Nothing here.</div>`;
  } else {
    const list = S.props.filter((p) => p.status !== "pending");
    body = list.length ? list.map(pcard).join("") : `<div class="empty">Nothing here.</div>`;
  }
  return `<aside class="win dock" aria-label="Assistant">
    <div class="dh"><span class="hud">[ Assistant ]</span>${S.ui.atab === "chat" && S.chat.length ? `<button type="button" class="btn small" data-a="chatclear">Clear</button>` : ""}<button type="button" class="pgx" data-a="asst" aria-label="Close">×</button></div>
    <div class="tabs" role="tablist">${[["chat", "Chat"], ["prop", `Proposals${pending ? ` (${pending})` : ""}`], ["log", "Log"]].map(([k, l]) => `<button type="button" role="tab" class="hud ${S.ui.atab === k ? "on" : ""}" data-a="atab" data-k="${k}">${l}</button>`).join("")}</div>
    <div class="dbody">${body}</div>
    ${S.ui.atab === "chat" ? `<form class="dfoot" data-f="chat"><textarea id="draft" name="text" aria-label="Message" placeholder="Ask, or change a task or a goal…" rows="1">${esc(S.ui.draft)}</textarea><button class="btn primary hud" ${S.ui.sending ? "disabled" : ""}>Send</button></form>` : ""}
  </aside>`;
}

// ------------------------------------------------------------------ overlays
function overlays() {
  let out = "";
  const md = S.ui.modal;
  if (md) {
    if (md.kind === "measure") {
      out += `<div class="modal" data-a="mclose" data-self="1"><form class="win dialog ${md.gold ? "goldd" : ""}" role="dialog" aria-modal="true" aria-label="${esc(md.title)}" data-f="measure">
        <span class="dt hud">[ ${esc(md.title)} ]</span>
        <label class="unit"><input id="mval" class="big grow" name="value" value="${esc(S.ui.mval)}" aria-label="Value" inputmode="decimal" autocomplete="off" data-autofocus>${esc(md.unit || "")}</label>
        ${md.err ? `<span class="err">${esc(md.err)}</span>` : ""}
        <div class="right"><button type="button" class="btn" data-a="mclose">Cancel</button><button class="btn ${md.gold ? "gold" : "primary"} hud">Save</button></div></form></div>`;
    } else if (md.kind === "confirm") {
      out += `<div class="modal" data-a="mclose" data-self="1"><div class="win dialog" role="dialog" aria-modal="true" aria-label="${esc(md.title)}">
        <span class="dt hud">[ ${esc(md.title)} ]</span><p>${esc(md.text)}</p>
        <div class="right"><button type="button" class="btn" data-a="mclose">Cancel</button><button type="button" class="btn ${md.danger ? "danger" : "primary"} hud" data-a="mok">${esc(md.ok || "Confirm")}</button></div></div></div>`;
    } else if (GMODALS[md.kind]) out += `<div class="modal top" data-a="mclose" data-self="1"><div class="win dlg" role="dialog" aria-modal="true" aria-label="${esc(md.d ? md.d.name : "Goal")}">${GMODALS[md.kind](md)}</div></div>`;
  }
  if (S.ui.diffOpen) out += diffView();
  if (S.ui.toast) out += `<div class="win toast" role="status">${esc(S.ui.toast)}${S.ui.undo ? `<button type="button" class="btn small hud" data-a="undo">Undo</button>` : ""}</div>`;
  return out;
}

// ------------------------------------------------------------------ difficulty
const monthYear = (s) => { const d = pday(s); return `${MS[d.getMonth()]} ${d.getFullYear()}`; };

function diffView() {
  const D = S.diff, pick = S.ui.diffPick, cur = S.status.difficulty;
  const by = (m) => !D ? `<span class="spin"></span>` : m.p1_by ? monthYear(m.p1_by) : "—";
  const byCls = (m) => D && m.p1_late ? "dc late" : "dc";
  const modes = D ? D.modes : Object.entries(MODES).map(([id, m]) => ({ id, name: m.name, rank: "", desc: "", tasks: m.tasks, n: 0, focus: "", rest: "" }));
  const cards = modes.map((m) => {
    const on = m.id === pick;
    return `<button type="button" class="dm ${m.id} ${on ? "on" : ""}" data-a="dpick" data-k="${m.id}" aria-pressed="${on}">
      <span class="dtop"><span class="dbadge">${dIcon(m.id, 40)}</span>${on ? `<span class="dchip hud">Selected</span>` : ""}</span>
      <span class="dnm"><span class="dname hud">${esc(m.name)}</span><span class="drank hud">${esc(m.rank)}</span></span>
      <span class="ddesc">${esc(m.desc)}</span>
      <span class="dload"><span class="dlr"><span class="hud dl">Tasks per day</span><span class="hud dv">${esc(m.tasks)}</span></span>
        <span class="pips">${Array.from({ length: 8 }, (_, i) => `<span class="${i < m.n ? "on" : ""}"></span>`).join("")}</span></span>
      <span class="dstats"><span><span class="hud dl">Focus</span><b class="hud">${esc(m.focus)}</b></span><span><span class="hud dl">Rest days</span><b class="hud">${esc(m.rest)}</b></span>
        <span><span class="hud dl">P1 goals by</span><b class="hud ${byCls(m)}">${by(m)}</b></span></span></button>`;
  }).join("");
  const name = MODES[pick].name, busy = S.ui.diffBusy ? "disabled" : "";
  const foot = `<button type="button" class="btn dgo ${pick} hud" data-a="dgo" ${busy}>${!cur ? "Start on" : pick === cur ? "Keep" : "Switch to"} ${name}</button>`;
  return `<div class="diffo ${S.ui.diffFresh ? "fresh" : ""}" role="dialog" aria-modal="true" aria-label="Choose your difficulty"><div class="dwrap">
    <button type="button" class="dx" data-a="dclose" aria-label="Close">×</button>
    <div class="dhead"><span class="hud dk">[ System ]</span><h1 class="hud dt">Choose your difficulty</h1>
      ${D && D.season ? `<span class="hud ds">Season ${D.season} · ${D.goals} goals</span>` : ""}</div>
    <div class="dgrid">${cards}</div>
    <div class="dbtm">${foot}</div></div></div>`;
}

// ------------------------------------------------------------------ measure parsing
function parseValue(raw, fmt) {
  let s = String(raw).trim().toLowerCase().replace(/\s|€/g, "");
  if (fmt === "time" && s.includes(":")) { const [m, sec] = s.split(":"); return (+m) * 60 + (+sec || 0); }
  if (s.endsWith("k")) return parseFloat(s.replace(",", ".")) * 1000;
  s = s.replace(/,(?=\d{3}\b)/g, "").replace(",", ".");
  return parseFloat(s);
}
function showValue(v, fmt) {
  if (v == null) return "";
  if (fmt === "time") return `${Math.floor(v / 60)}:${pad(Math.round(v % 60))}`;
  return String(Math.round(v * 100) / 100);
}

// a fixed placeholder where an element was: the orbs start from there after the element is re-rendered away
function ghostOf(el) {
  const r = el.getBoundingClientRect(), g = document.createElement("div");
  g.style.cssText = `position:fixed;left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px;pointer-events:none`;
  document.body.appendChild(g);
  setTimeout(() => g.remove(), 3000);
  return g;
}

// ------------------------------------------------------------------ actions
const A = {
  go: (el) => go(el.dataset.k),
  notif: () => guard(async () => {
    S.ui.fresh = new Set(S.status.notices.alerts.filter((a) => a.fresh).map((a) => a.key));
    await go("notif");
    await api("POST", "/api/notices/read"); await loadStatus(); render();
  }),
  cday: (el) => { if (!S.ui.cmonth) S.ui.cmonth = (S.ui.cday || todayStr()).slice(0, 7); S.ui.cday = el.dataset.day; render(); },
  mday: (el) => { if (!S.ui.mmonth) S.ui.mmonth = (S.ui.mday || todayStr()).slice(0, 7); S.ui.mday = el.dataset.day; render(); },
  cmonth: (el) => { const d = +el.dataset.d; if (!d) { S.ui.cday = todayStr(); S.ui.cmonth = ""; } else S.ui.cmonth = moveMonth(S.ui.cmonth || (S.ui.cday || todayStr()).slice(0, 7), d); render(); },
  mmonth: (el) => { S.ui.mmonth = moveMonth(S.ui.mmonth || todayStr().slice(0, 7), +el.dataset.d); render(); },
  evadd: () => { S.ui.modal = { kind: "event", id: null, text: "", day: (S.screen === "cal" ? S.ui.cday : S.ui.mday) || todayStr(), time: "", err: "" }; render(); },
  evedit: (el) => { const e = S.cal.find((x) => x.kind === "todo" && x.id === +el.dataset.id); if (e) { S.ui.modal = { kind: "event", id: e.id, text: e.text, day: e.day, time: e.time || "", done: e.done, err: "" }; render(); } },
  evok: (el) => { const md = S.ui.modal, body = { text: md.text.trim(), day: md.day, time: md.time || null }; if (S.screen === "cal") { S.ui.cday = md.day; S.ui.cmonth = md.day.slice(0, 7); } else { S.ui.mday = md.day; S.ui.mmonth = md.day.slice(0, 7); } closeThen(el, () => (md.id ? api("PATCH", `/api/tasks/${md.id}`, body) : api("POST", "/api/tasks", body)), `${body.text} · ${ddmm(md.day)}`); },
  evdel: (el) => { const md = S.ui.modal; closeThen(el, () => api("DELETE", `/api/tasks/${md.id}`), `${md.text} deleted`); },
  fold: () => { S.ui.doneOpen = !S.ui.doneOpen; render(); },
  readday: (el) => guard(async () => {
    const day = el.dataset.day, before = S.status;
    if (S.ui.autoBusy) return;
    S.ui.autoBusy = day; render();
    let r;
    try { if (!S.status.auto.ready) await api("POST", "/api/auto/goals"); r = await api("POST", "/api/auto/day", { day }); } finally { S.ui.autoBusy = ""; render(); }
    S.road = null; await loadScreen();
    earn(null, before, await api("GET", "/api/status"));
    const n = r.result.activity.length;
    toast(n ? `${dLabel(day)}: ${r.result.activity.map((a) => a.goal).join(", ")}` : `${dLabel(day)}: no work on a goal`);
    if (r.result.questions.length) openAsk(r.result.questions);
  }),
  ask: () => guard(async () => openAsk(await api("GET", "/api/auto/questions"))),
  did: (el) => { const v = findDid(el.dataset.id); if (v) { S.ui.modal = { kind: "did", v }; render(); } },
  undo: () => { const fn = S.ui.undo; S.ui.toast = ""; S.ui.undo = null; if (fn) guard(async () => { await fn(); S.road = null; await refresh(); }); },
  menu: () => { S.ui.menu = !S.ui.menu; render(); },
  pg: () => { S.ui.pgOpen = !S.ui.pgOpen; render(); },
  miles: () => { S.ui.milesOpen = !S.ui.milesOpen; render(); },
  wk: (el) => guard(async () => {
    const d = +el.dataset.d;
    S.weekStart = d === 0 ? null : iso(addDays(pday(S.week.start), d));
    S.week = await api("GET", "/api/week" + (S.weekStart ? `?start=${S.weekStart}` : "")); render();
  }),
  month: (el, e) => {
    const i = +el.dataset.i;
    if (e.shiftKey && S.ui.mAnchor != null) { const a = Math.min(S.ui.mAnchor, i), b = Math.max(S.ui.mAnchor, i); S.ui.months = Array.from({ length: b - a + 1 }, (_, k) => a + k); }
    else { S.ui.months = [i]; S.ui.mAnchor = i; }
    render();
  },
  view: (el) => { S.ui.view = el.dataset.k; render(); },
  deltask: (el, e) => { e.preventDefault(); guard(async () => { await api("DELETE", `/api/tasks/${el.dataset.id}`); await refresh(); }); },
  gold: () => {
    const gd = S.status.gold; if (!gd) return;
    S.ui.mval = gd.value == null ? "" : String(Math.round(gd.value));
    S.ui.modal = { kind: "measure", goal: gd.goal_id, fmt: "eur", unit: "€", title: "Gold", gold: true }; render();
  },
  mclose: (el, e) => { if (el.dataset.self && (e.target !== el || lastDown !== el)) return; S.ui.modal = null; render(); },
  mok: (el) => { const md = S.ui.modal, from = ghostOf(el); S.ui.modal = null; render(); guard(() => md.run(from)); },
  lvclose: () => lvClose(),
  asst: () => { S.ui.asst = !S.ui.asst; render(); if (S.ui.asst) guard(async () => { await loadAssistant(); render(); }); },
  atab: (el) => { S.ui.atab = el.dataset.k; render(); guard(async () => { await loadAssistant(); render(); }); },
  chatclear: () => guard(async () => { await api("DELETE", "/api/chat"); S.chat = []; render(); }),
  prop: (el) => guard(async () => {
    const before = S.status;
    const r = await api("POST", `/api/proposals/${el.dataset.id}/${el.dataset.k}`);
    await loadAssistant(); await loadScreen();
    if (r.proposal.status === "failed") toast(r.proposal.error || "failed");
    earn(el, before, r.status);
  }),
  impstart: () => guard(async () => {
    S.ui.impBusy = "Reading the note…"; S.ui.imp = null; S.ui.impErr = ""; S.ui.impOk = false; render();
    try { S.ui.imp = await api("POST", "/api/import/preview"); const I = S.ui.imp; S.ui.impKind = ["new", "changed", "removed", "skipped"].find((k) => (I[k] || []).length) || "new"; }
    catch (e) { S.ui.impErr = e.message; }
    S.ui.impBusy = ""; render();
  }),
  impk: (el) => { S.ui.impKind = el.dataset.k; render(); },
  impcancel: () => guard(async () => { if (S.ui.imp) await api("POST", `/api/import/${S.ui.imp.id}/cancel`); S.ui.imp = null; S.ui.impErr = ""; render(); }),
  impapply: () => guard(async () => {
    if (!S.ui.impOk) return;
    S.ui.impBusy = "Backing up and importing…"; render();
    try {
      const r = await api("POST", `/api/import/${S.ui.imp.id}/apply`, { confirm: true }); S.ui.imp = null; S.ui.impErr = "";
      S.ui.fix = {};
      toast(r.to_fix ? `Imported · ${plural(r.to_fix, "goal")} to fix` : "Imported");
      if (r.to_fix) { S.ui.gtab = "fix"; S.screen = "goals"; }
      if (r.choose_difficulty) S.ui.diffSkip = false;
    }
    catch (e) { S.ui.impErr = e.message; }
    S.ui.impBusy = ""; S.road = null; S.goals = null; await refresh();
  }),
  dpick: (el) => { S.ui.diffPick = el.dataset.k; render(); },
  dclose: () => { S.ui.diffOpen = false; S.ui.diffSkip = true; render(); },
  diff: () => guard(openDiff),
  dgo: () => guard(async () => {
    const pick = S.ui.diffPick;
    if (pick === S.status.difficulty) return A.dclose();
    S.ui.diffBusy = true; render();
    try { await api("POST", "/api/difficulty", { mode: pick }); S.ui.diffOpen = false; toast(`Difficulty: ${MODES[pick].name}`); } finally { S.ui.diffBusy = false; }
    S.road = null; await refresh();
  }),
  aiset: (el) => guard(async () => { S.note.ai = (await api("POST", "/api/ai", { provider: el.dataset.k })).ai; await loadStatus(); render(); }),
  backup: () => guard(async () => { await api("POST", "/api/backups"); S.note = await api("GET", "/api/note"); render(); }),
  restore: (el) => {
    S.ui.modal = { kind: "confirm", title: "Restore", text: `${el.dataset.k} — the current data is backed up first.`, ok: "Restore", run: async () => {
      await api("POST", `/api/backups/${encodeURIComponent(el.dataset.k)}/restore`, { confirm: true }); S.road = null; S.goals = null; await refresh(); toast("Restored");
    } };
    render();
  },
  layout: (el) => { S.ui.layout = el.dataset.k; ls.setItem("sys-layout", S.ui.layout); render(); },
  pushon: () => guard(enablePush),
  pushtest: () => guard(async () => { const r = await api("POST", "/api/push/test"); toast(r.sent ? `Sent to ${r.sent} device(s)` : "No device subscribed"); }),
  logout: () => { ls.removeItem("sys-token"); S.status = null; render(); },
};

Object.assign(A, GA, PA);

async function enablePush() {
  const reg = await navigator.serviceWorker.ready;
  if ((await Notification.requestPermission()) !== "granted") return toast("Notifications blocked");
  const { key } = await api("GET", "/api/push/key");
  const raw = atob(key.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - key.length % 4) % 4));
  const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: Uint8Array.from(raw, (c) => c.charCodeAt(0)) });
  const r = await api("POST", "/api/push/subscribe", sub.toJSON());
  toast(`Notifications on · ${r.devices} device(s)`);
}

// an empty spot of the roadmap: not a bar (its own click ends in barUp), nor the plan below
const clearsRoad = (e) => S.screen === "road" && S.ui.rview === "gantt" && Date.now() - (barUp.at || 0) > 400 && e.target.closest("main.mainc") && !e.target.closest("#plan,[data-tip]");
document.addEventListener("click", (e) => {
  if (e.target.closest("[data-bar]")) return;
  const el = e.target.closest("[data-a]");
  if (!el) {
    if (clearsRoad(e)) { S.ui.gsel = []; S.ui.months = null; render(); }
    else if (e.target.closest("#pertbox") && !pert.moved && !e.target.closest(".pzoom") && (S.ui.pert.sel || S.ui.pert.cut)) { S.ui.pert.sel = ""; S.ui.pert.cut = null; render(); }
    return;
  }
  const fn = A[el.dataset.a];
  if (fn) fn(el, e);
});

document.addEventListener("change", (e) => {
  const el = e.target, c = el.dataset && el.dataset.c;
  if (!c) return;
  const id = el.dataset.id, done = el.checked;
  if (c === "task") {
    const t = S.screen === "today" && rowOf(id), body = { done };
    if (done && t && t.rate != null) body.hours = hoursOf(t);
    delete S.ui.worked[id];
    change(el, () => api("POST", `/api/tasks/${id}/done`, body), !done ? "" : (r) => (r.result ? `${r.result.goal}: ${num1(r.result.before)} h → ${num1(r.result.left)} h left` : "Completed"),
      done && (() => api("POST", `/api/tasks/${id}/done`, { done: false })));
  } else if (c === "tickrow") {
    const p = el.dataset.p, send = (on) => api("POST", gurl(id, "/tick"), { period: p, done: on });
    change(el, () => send(done), done ? "Completed" : "", done && (() => send(false)));
  } else if (c === "step") {
    const send = (on) => api("POST", gurl(id, "/check"), { index: +el.dataset.i, done: on });
    change(el, () => send(done), done ? "Completed" : "", done && (() => send(false)));
  } else if (c === "stepval") {
    const v = parseValue(el.value, "n");
    if (Number.isFinite(v)) change(el, () => api("POST", gurl(id, "/check"), { index: +el.dataset.i, value: v }), "Saved");
  } else if (c === "value") {
    const t = rowOf(id), v = parseValue(S.ui.vals[id] ?? "", t.fmt), drop = () => api("DELETE", gurl(id, "/measure"));
    delete S.ui.vals[id];
    change(el, () => (done ? api("POST", gurl(id, "/measure"), { value: v }) : drop()), done ? `${t.text}: ${fmtVal(v, t)}` : "", done && drop);
  } else if (c === "fixtype") { const g = S.ui.fix[id]; g.type = el.value; g.err = ""; render(); saveDraft(g); }
  else if (c === "md") { const md = S.ui.modal; if (md.kind === "edit") md.v[el.dataset.k] = el.value; else md[el.dataset.k] = el.value; if (el.dataset.k === "src") render(); else patchModal(); if (md.kind === "edit") previewSoon(); }
  else if (c === "askgoal") { if (el.value) sendAnswer({ goal_id: el.value }); }
  else if (c === "qg") { S.ui.qg = el.value; render(); }
  else if (c === "impok") { S.ui.impOk = el.checked; render(); }
});

document.addEventListener("focusout", (e) => { if (e.target.dataset && e.target.dataset.i === "fix" && S.ui.fix[e.target.dataset.id]) saveDraft(S.ui.fix[e.target.dataset.id]); });
let lastDown = null;
document.addEventListener("pointerdown", (e) => { lastDown = e.target; }, true);

document.addEventListener("input", (e) => {
  const i = e.target.dataset && e.target.dataset.i;
  if (i === "val" || i === "worked") return rowInput(e.target);
  if (i && ["fix", "md", "mdstep"].includes(i)) return goalInput(e.target);
  if (e.target.id === "draft") { S.ui.draft = e.target.value; e.target.style.height = "40px"; e.target.style.height = Math.min(140, e.target.scrollHeight) + "px"; }
  if (e.target.id === "qa") S.ui.qa = e.target.value;
  if (e.target.id === "qh") S.ui.qh = e.target.value;
  if (e.target.id === "mval") S.ui.mval = e.target.value;
});

document.addEventListener("keydown", (e) => {
  if (e.target.id === "draft" && e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.target.form.requestSubmit(); }
  if (e.key === "Enter" && e.target.dataset && ["val", "worked"].includes(e.target.dataset.i)) { const b = e.target.closest(".task").querySelector("input[type=checkbox]"); if (!b.disabled) b.click(); return; }
  if ((e.key === "F9" || (e.ctrlKey && e.altKey && e.code === "KeyL")) && !/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName)) { e.preventDefault(); return demoLevelUp(); }
  if (e.key === "Escape") {
    if (S.ui.lvQueue.length) return lvClose();
    if (S.ui.diffOpen) { S.ui.diffOpen = false; S.ui.diffSkip = true; return render(); }
    if (S.ui.modal) { S.ui.modal = null; render(); } else if (S.ui.asst) { S.ui.asst = false; render(); } else if (S.ui.menu) { S.ui.menu = false; render(); }
  }
});

document.addEventListener("submit", (e) => {
  const f = e.target, kind = f.dataset.f;
  if (!kind) return;
  e.preventDefault();
  if (kind === "login") {
    ls.setItem("sys-token", new FormData(f).get("token").trim()); S.ui.loginErr = "";
    return start();
  }
  if (kind === "todo") {
    const text = S.ui.qa.trim(); if (!text) return;
    const goal_id = S.ui.qg || undefined, h = parseFloat(String(S.ui.qh || "").replace(",", "."));
    S.ui.qa = ""; S.ui.qg = ""; S.ui.qh = "";
    return guard(async () => { await api("POST", "/api/tasks", { text, day: S.today ? S.today.date : undefined, goal_id, hours: isPlanned(goal_id) && h > 0 ? h : undefined }); await refresh(); });
  }
  if (kind === "chat") {
    const text = S.ui.draft.trim(); if (!text || S.ui.sending) return;
    S.ui.draft = ""; S.ui.sending = true;
    S.chat = S.chat.concat([{ role: "user", text, id: -1 }]); render();
    return guard(async () => {
      try { await api("POST", "/api/chat", { text }); } finally { S.ui.sending = false; }
      await loadAssistant(); await loadStatus(); render();
    }).finally(() => { S.ui.sending = false; render(); });
  }
  if (kind === "measure") {
    const md = S.ui.modal, v = parseValue(S.ui.mval, md.fmt);
    if (!isFinite(v)) { md.err = "Invalid value"; return render(); }
    const btn = f.querySelector("button:not([type=button])");
    return closeThen(btn, () => api("POST", gurl(md.goal, "/measure"), { value: v }), `${md.title}: ${fmtVal(v, { fmt: md.fmt, unit: md.unit })}`, () => api("DELETE", gurl(md.goal, "/measure")));
  }
});

document.addEventListener("pointerdown", (e) => { if (e.target.closest("[data-bar]")) barDown(e); });
document.addEventListener("pointermove", barMove);
document.addEventListener("pointerup", barUp);
document.addEventListener("pointercancel", barCancel);
document.addEventListener("visibilitychange", () => { if (!document.hidden && S.status) guard(() => refresh()); });
window.addEventListener("resize", () => { clearTimeout(window.__rz); window.__rz = setTimeout(render, 150); });

// polling while the assistant is open
setInterval(() => {
  if (!S.status || document.hidden || S.ui.hold || S.ui.lvQueue.length || drag) return;
  if (S.ui.asst && !S.ui.modal) guard(async () => { await loadStatus(); if (S.ui.asst && !S.ui.sending) await loadAssistant(); render(); });
}, 12000);

// tooltips of the roadmap steps: [data-tip] shows its text near the pointer
const showTip = (el, x, y) => tipAt(el.dataset.tip, x, y);
function tipAt(html, x, y) {
  let t = document.getElementById("tip");
  if (!t) { t = document.createElement("div"); t.id = "tip"; t.className = "win tip"; t.setAttribute("role", "tooltip"); document.body.appendChild(t); }
  t.innerHTML = html;
  t.style.display = "block";
  const w = t.offsetWidth, h = t.offsetHeight;
  t.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, x + 12)) + "px";
  t.style.top = (y + h + 24 > window.innerHeight ? y - h - 12 : y + 16) + "px";
}
function hideTip() { const t = document.getElementById("tip"); if (t) t.style.display = "none"; }
document.addEventListener("pointermove", (e) => {
  if (drag) return;
  const el = e.target.closest && e.target.closest("[data-tip]");
  if (el && e.pointerType === "mouse") showTip(el, e.clientX, e.clientY); else if (e.pointerType === "mouse") hideTip();
});
document.addEventListener("pointerdown", (e) => {
  const el = e.target.closest && e.target.closest("[data-tip]");
  if (el && e.pointerType !== "mouse") { showTip(el, e.clientX, e.clientY); clearTimeout(hideTip.t); hideTip.t = setTimeout(hideTip, 2600); }
});

async function start() {
  // an instance without a token (NO_AUTH): no login screen
  if (!ls.getItem("sys-token")) {
    try { const h = await (await fetch("/api/health")).json(); if (h.auth === false) ls.setItem("sys-token", "open"); } catch { /* offline */ }
  }
  render();
  if (!ls.getItem("sys-token")) return;
  const q = new URLSearchParams(location.search);
  if (q.get("asst")) { S.ui.asst = true; S.ui.atab = q.get("asst") === "prop" ? "prop" : "chat"; history.replaceState(null, "", "/"); }
  await guard(() => refresh(S.ui.asst));
}

if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js").catch(() => {});
start();
