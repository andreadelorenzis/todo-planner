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
const NAV = [["today", "Today"], ["week", "Week"], ["road", "Roadmap"], ["goals", "Goals"], ["status", "Status"]];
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
const dIcon = (id, size) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${DICON[id]}</svg>`;

const ls = window.localStorage;
const S = {
  screen: ls.getItem("sys-screen") || "today",
  status: null, today: null, week: null, weekStart: null, road: null, goals: null, note: null, props: [], chat: [], diff: null,
  ui: {
    menu: false, pgOpen: window.innerWidth > 900, layout: ls.getItem("sys-layout") || "side", milesOpen: true,
    cat: "All", pri: "All", sort: "xp", months: null, mAnchor: null, gsel: [], gAnchor: null, view: "week", plus: false,
    asst: false, atab: "chat", sending: false, imp: null, impKind: "new", impOk: false, impBusy: "", impErr: "",
    modal: null, demo: false, lvQueue: [], disp: null, hold: null, flash: {}, glow: false, toast: "", loginErr: "",
    draft: "", qa: "", mval: "", diffOpen: false, diffPick: null, diffSkip: true, diffBusy: false, tip: null,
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

function toast(text) {
  S.ui.toast = text;
  render();
  clearTimeout(toast.t);
  toast.t = setTimeout(() => { S.ui.toast = ""; render(); }, 4200);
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
  if (s === "today") S.today = await api("GET", "/api/today");
  else if (s === "week") S.week = await api("GET", "/api/week" + (S.weekStart ? `?start=${S.weekStart}` : ""));
  else if (s === "road") S.road = await api("GET", "/api/roadmap");
  else if (s === "goals") S.goals = await api("GET", "/api/goals");
  else if (s === "set") S.note = await api("GET", "/api/note");
  if (s === "road" && !S.goals) S.goals = await api("GET", "/api/goals");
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
  app.innerHTML = header() + `<div class="bodyrow"><main class="mainc ${S.ui.layout === "card" && S.ui.pgOpen && S.status.season ? "cardpad" : ""}">${screen()}</main>${panel()}</div>` + assistant() + overlays();
  lvlRender();
  const m2 = app.querySelector("main.mainc"); if (m2) m2.scrollTop = keep.main;
  const d2 = app.querySelector(".dbody"); if (d2) d2.scrollTop = keep.dbody == null || keep.dAtEnd ? d2.scrollHeight : keep.dbody;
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
  const cur = (k) => (S.screen === k ? 'aria-current="page"' : "");
  return `<header class="top">
    <nav aria-label="Navigation" class="navlinks">${NAV.map(([k, l]) => `<button type="button" class="navb hud" data-a="go" data-k="${k}" ${cur(k)}>${l}</button>`).join("")}</nav>
    <div class="grow"></div>
    <button type="button" class="iconbtn gear" data-a="go" data-k="set" aria-label="Settings" title="Settings" ${cur("set")}>${GEAR}</button>
    <button type="button" class="burger" data-a="menu" aria-label="Menu" aria-expanded="${S.ui.menu}">${BURGER}</button>
    ${S.ui.menu ? `<div class="mmenu win" role="menu">${NAV.concat([["set", "Settings"]]).map(([k, l]) => `<button type="button" role="menuitem" class="hud" data-a="go" data-k="${k}" ${cur(k)}>${l}</button>`).join("")}</div>` : ""}
  </header>`;
}

function screen() {
  if (!S.status.season && S.screen !== "set") return `<div class="page narrow"><h1 class="title hud glow">Quest info</h1>
    <section class="win set"><span class="st hud">No goals yet</span><div><button class="btn primary hud" data-a="go" data-k="set">Import the goals note</button></div></section></div>`;
  return ({ today: todayView, week: weekView, road: roadView, goals: goalsView, status: statusView, set: settingsView }[S.screen] || todayView)();
}

// ------------------------------------------------------------------ Today
function taskRow(t) {
  const xp = t.xp > 0 ? `+${fmtN(t.xp)} XP` : "—";
  const meta = [t.late ? `<span class="late">${dLabel(t.day)}</span>` : "", esc(t.goal || ""), t.minutes ? `${t.minutes} min` : ""].filter(Boolean).join(" · ");
  const canDel = !t.done && t.source === "adhoc";
  return `<label class="task ${t.done ? "done" : ""}">
    <input type="checkbox" data-c="task" data-id="${t.id}" ${t.done ? "checked" : ""} aria-label="${esc(t.text)}">
    <span class="tx"><span class="t1">${esc(t.text)}</span><span class="t2">${meta || "&nbsp;"}</span></span>
    ${t.stats ? `<span class="tag hud hide-sm">${esc(t.stats)}</span>` : ""}
    <span class="xp hud">${xp}</span>
    ${canDel ? `<button type="button" class="del" data-a="deltask" data-id="${t.id}" aria-label="Delete">×</button>` : ""}
  </label>`;
}

function todayView() {
  const T = S.today;
  if (!T) return loading();
  const d = pday(T.date);
  const tasks = T.tasks, done = tasks.filter((t) => t.done && !t.late).length, all = tasks.filter((t) => !t.late).length;
  return `<div class="page narrow">
    <div><div class="kicker hud">${DFULL[(d.getDay() + 6) % 7]}, ${MS[d.getMonth()]} ${d.getDate()} · ${done} of ${all} done</div>
      <h1 class="title hud glow">Quest info</h1></div>
    <section class="win tasks">${tasks.length ? tasks.map(taskRow).join("") : `<div class="empty">No quests today.</div>`}</section>
    <form class="win add" data-f="todo"><span class="hud" style="color:var(--accent2);font-size:18px">&gt;</span>
      <input id="qa" name="text" aria-label="Add a todo" placeholder="Add a todo" autocomplete="off" value="${esc(S.ui.qa)}">
      <button class="btn primary hud">Add</button></form>
  </div>`;
}
const loading = () => `<div class="page"><span class="muted"><span class="spin"></span>Loading…</span></div>`;

// ------------------------------------------------------------------ Week
function weekView() {
  const W = S.week;
  if (!W) return loading();
  const start = pday(W.start), end = pday(W.end);
  const first = new Date(start.getFullYear(), start.getMonth(), 1);
  const wom = Math.ceil((start.getDate() + ((first.getDay() + 6) % 7)) / 7);
  const nDone = W.days.reduce((a, d) => a + d.tasks.filter((t) => t.done).length, 0);
  const today = todayStr();
  const days = W.days.map((d) => `<div class="win day ${d.date === today ? "today" : ""}"><span class="dn hud">${dLabel(d.date)}</span>
    ${d.tasks.map((t) => `<label class="wtask ${t.done ? "done" : ""}"><span class="r1"><input type="checkbox" data-c="task" data-id="${t.id}" ${t.done ? "checked" : ""}><span>${esc(t.text)}</span></span>
      ${t.goal || t.xp > 0 ? `<span class="r2"><span>${esc(t.goal || "")}</span><b class="hud">${t.xp > 0 ? "+" + fmtN(t.xp) + " XP" : ""}</b></span>` : ""}</label>`).join("")}</div>`).join("");
  const miles = S.ui.milesOpen
    ? `<section class="miles" aria-label="Weekly milestones"><div class="hd"><span class="hud">Milestones</span><button type="button" class="x" data-a="miles" aria-label="Collapse milestones">›</button></div>
      ${W.milestones.length ? W.milestones.map((m) => `<label class="mile ${m.done ? "done" : ""}"><input type="checkbox" data-c="mile" data-id="${m.id}" ${m.done ? "checked" : ""}><span><span class="a">${esc(m.text)}</span><span class="b">${esc(m.goal)}</span></span></label>`).join("") : `<div class="empty" style="color:var(--gold3)">—</div>`}</section>`
    : `<button type="button" class="milesrail hud" data-a="miles" aria-label="Open milestones"><span class="ar">‹ </span>Milestones</button>`;
  return `<div class="page">
    <div style="display:flex;align-items:flex-end;gap:12px;flex-wrap:wrap"><div class="grow"><div class="kicker hud">${MF[start.getMonth()]} · week ${wom} · ${nDone} tasks done</div>
      <h1 class="title hud">${MS[start.getMonth()]} ${start.getDate()} – ${start.getMonth() !== end.getMonth() ? MS[end.getMonth()] + " " : ""}${end.getDate()}</h1></div>
      <div class="wnav"><button class="btn small" data-a="wk" data-d="-7" aria-label="Previous week">‹</button><button class="btn small hud" data-a="wk" data-d="0">This week</button><button class="btn small" data-a="wk" data-d="7" aria-label="Next week">›</button></div></div>
    <div class="wkwrap"><div class="weekgrid ${S.ui.milesOpen ? "" : "closed"}">${days}${miles}</div></div>
  </div>`;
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
    const cls = ["bar", r.priority === "P1" ? "p1" : "", r.done ? "done" : "", sel ? "sel" : "", gsel.length && !sel ? "dim" : ""].join(" ");
    const steps = (R.steps || {})[r.id] || [];
    const lane = steps.map((st) => {
      const a = Math.max(0, posPct(rg, st.start)), b = Math.min(100, posPct(rg, iso(addDays(pday(st.end), 1))));
      const tip = `<b>${esc(st.text)}</b><br>${st.hours} h · ${ddmm(st.start)} → ${ddmm(st.end)}${st.due ? ` · due ${ddmm(st.due)}` : ""}<br><span class="muted">${st.source === "note" ? "From the note" : "Step proposed by the AI"}</span>`;
      const late = st.due && st.end > st.due;
      return `<span class="sb ${st.source === "note" ? "note" : "ai"} ${gsel.length && !sel ? "dim" : ""}" style="left:${a}%;width:calc(${Math.max(0.4, b - a)}% - 2px)" data-tip="${esc(tip)}"></span>`
        + (st.due ? `<span class="due ${late ? "late" : ""}" style="left:${posPct(rg, st.due)}%" data-tip="${esc(tip)}"></span>` : "");
    }).join("");
    return `<div class="grow-row"><span class="gname" title="${esc(r.name)}"><b class="hud">${r.priority}</b>${esc(r.name)}</span>
      <div class="track ${steps.length ? "lane" : ""}">${mlines}${nowL >= 0 && nowL <= 100 ? `<span class="now" style="left:${nowL}%"></span>` : ""}${lane}
        <div class="${cls}" data-bar="${esc(r.id)}" data-s="${r.start}" data-e="${r.end}" style="left:${left}%;width:${Math.max(0.8, right - left)}%" title="${esc(r.name)} · ${ddmm(r.start)} → ${ddmm(r.end)}">
          <span class="h l" data-h="l"></span>${Math.round(100 * r.pct)}%<span class="h r" data-h="r"></span></div></div></div>`;
  }).join("");
  const plus = `<div class="plus"><button type="button" class="btn small hud" data-a="plus" aria-expanded="${S.ui.plus}" ${R.undated.length ? "" : "disabled"}>+ Goal</button>
    ${S.ui.plus ? `<div class="plusmenu win" role="menu">${R.undated.map((u) => `<button type="button" role="menuitem" data-a="place" data-id="${esc(u.id)}"><b class="hud" style="color:var(--accent2)">${u.priority}</b> ${esc(u.name)}</button>`).join("")}</div>` : ""}</div>`;
  // the plan below: milestones of the selected months, filtered by the selected goals
  const vis = (m) => !gsel.length || gsel.includes(m.goal_id);
  const gname = Object.fromEntries(R.rows.concat(R.undated).map((r) => [r.id, r.name]));
  // the plan's hours: on the milestones of the goal, or a line of their own where the goal has none
  const withHours = (items, hours) => {
    const seen = new Set();
    const out = items.map((m) => { const first = !seen.has(m.goal_id); seen.add(m.goal_id); return { ...m, h: first ? hours[m.goal_id] : null }; });
    Object.entries(hours).sort((a, b) => b[1] - a[1]).forEach(([gid, h]) => {
      if (vis({ goal_id: gid }) && !items.some((m) => m.goal_id === gid)) out.push({ goal_id: gid, goal: gname[gid] || gid, text: "", h, hoursOnly: true });
    });
    return out;
  };
  let cards = [];
  if (S.ui.view === "week") {
    msel.forEach((mi) => {
      const mo = R.months[mi];
      (R.weeks[mo] || []).forEach((w, k) => {
        const items = withHours(R.milestones.filter((m) => m.week === w && vis(m)), (R.hours || {})[w] || {});
        const tot = Object.values((R.hours || {})[w] || {}).reduce((a, b) => a + b, 0);
        cards.push({ title: `Week ${k + 1}`, sub: `${MS[+mo.slice(5, 7) - 1]} ${pday(w).getDate()}${tot ? ` · ${Math.round(tot)} h` : ""}`, items });
      });
    });
  } else {
    cards = msel.map((mi) => {
      const mo = R.months[mi];
      const ms = R.milestones.filter((m) => m.month === mo && vis(m));
      const goalsWithMonth = new Set(ms.filter((m) => !m.week).map((m) => m.goal_id));
      const hours = (R.month_hours || {})[mo] || {};
      const items = withHours(ms.filter((m) => !m.week || !goalsWithMonth.has(m.goal_id)), hours);
      const tot = Object.values(hours).reduce((a, b) => a + b, 0);
      return { title: `${MF[+mo.slice(5, 7) - 1]} ${mo.slice(0, 4)}`, sub: tot ? `${Math.round(tot)} h` : "", items };
    });
  }
  const warns = (R.warnings || []).filter((w) => vis(w));
  const title = msel.length === 1 ? `${MF[+R.months[msel[0]].slice(5, 7) - 1]} ${R.months[msel[0]].slice(0, 4)}`
    : `${MS[+R.months[msel[0]].slice(5, 7) - 1]} – ${MF[+R.months[msel[msel.length - 1]].slice(5, 7) - 1]} ${R.months[msel[msel.length - 1]].slice(0, 4)}`;
  const names = Object.fromEntries(R.rows.concat(R.undated).map((r) => [r.id, r.name]));
  return `<div class="page">
    <div style="display:flex;align-items:flex-end;gap:12px;flex-wrap:wrap"><div class="grow">${R.plan_approved || R.difficulty ? `<div class="kicker hud">${R.difficulty ? `${MODES[R.difficulty].name} · ` : ""}${R.plan_approved ? `plan approved on ${ddmm(R.plan_approved)}` : "no season plan yet"}</div>` : ""}
      <h1 class="title hud">Season roadmap</h1></div>${plus}</div>
    <section class="win gantt">
      <div class="grow-row head"><span class="hud kicker">Goal</span><div class="months" style="${cols}">${R.months.map((m, i) => `<button type="button" class="mbtn hud ${msel.includes(i) ? "on" : ""}" data-a="month" data-i="${i}">${MS[+m.slice(5, 7) - 1]}</button>`).join("")}</div></div>
      ${rows || `<div class="empty">—</div>`}
    </section>
    ${warns.length ? `<section class="warns">${warns.map((w) => `<div><b>${esc(gname[w.goal_id] || w.goal_id)}</b> · ${esc(w.text)}</div>`).join("")}</section>` : ""}
    <section id="plan" style="display:flex;flex-direction:column;gap:12px">
      <div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap"><h2 class="sub hud">${title}</h2>
        <span style="font-size:12px;color:var(--muted2)">${gsel.length ? "only: " + gsel.map((id) => esc(names[id] || id)).join(", ") : "all goals"}</span>
        <div class="grow"></div>
        <div class="seg" role="group" aria-label="View">${[["week", "Week"], ["month", "Month"]].map(([k, l]) => `<button type="button" class="hud ${S.ui.view === k ? "on" : ""}" data-a="view" data-k="${k}">${l}</button>`).join("")}</div></div>
      <div class="cards">${cards.map((c) => `<div class="win card"><div class="ch"><b class="hud">${esc(c.title)}</b><span class="kicker">${esc(c.sub)}</span></div>
        ${c.items.length ? c.items.map((it) => it.hoursOnly
          ? `<div class="mi hrs"><small>${esc(it.goal)} · ${it.h} h</small></div>`
          : `<div class="mi ${it.done ? "done" : ""}"><span>${esc(it.text)}</span><br><small>${esc(it.goal)}${it.h ? ` · ${it.h} h` : ""}</small></div>`).join("") : `<div class="empty">—</div>`}</div>`).join("")}</div>
    </section></div>`;
}

// gantt bars: drag to move, drag an edge to resize, click to filter
let drag = null;
function barDown(e) {
  const bar = e.target.closest("[data-bar]");
  if (!bar || e.button > 0) return;
  const track = bar.parentElement, rg = roadRange();
  drag = { bar, id: bar.dataset.bar, mode: e.target.dataset.h || "move", x0: e.clientX, w: track.getBoundingClientRect().width, rg,
    s: bar.dataset.s, e: bar.dataset.e, moved: false, ev: e };
  bar.setPointerCapture(e.pointerId);
}
function barMove(e) {
  if (!drag) return;
  const dx = e.clientX - drag.x0;
  if (Math.abs(dx) > 4) drag.moved = true;
  if (!drag.moved) return;
  const dd = Math.round(dx / drag.w * drag.rg.days);
  let s = pday(drag.s), en = pday(drag.e);
  if (drag.mode === "move") { s = addDays(s, dd); en = addDays(en, dd); }
  else if (drag.mode === "l") { s = addDays(s, dd); if (s > en) s = en; }
  else { en = addDays(en, dd); if (en < s) en = s; }
  drag.ns = iso(s); drag.ne = iso(en);
  const left = posPct(drag.rg, drag.ns), right = posPct(drag.rg, iso(addDays(en, 1)));
  drag.bar.style.left = left + "%"; drag.bar.style.width = Math.max(0.8, right - left) + "%";
  drag.bar.classList.add("dragging");
  drag.bar.title = `${ddmm(drag.ns)} → ${ddmm(drag.ne)}`;
}
async function barUp(e) {
  if (!drag) return;
  const d = drag; drag = null;
  if (!d.moved) return barClick(d.id, e);
  await guard(async () => { await api("PATCH", `/api/goals/${encodeURIComponent(d.id)}/span`, { start: d.ns, end: d.ne }); S.road = await api("GET", "/api/roadmap"); render(); });
}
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

// ------------------------------------------------------------------ Goals
function goalsView() {
  const G = S.goals;
  if (!G) return loading();
  const cats = ["All"].concat(G.categories);
  let gl = G.goals.filter((g) => (S.ui.cat === "All" || g.category === S.ui.cat) && (S.ui.pri === "All" || g.priority === S.ui.pri));
  gl = gl.slice().sort((a, b) => S.ui.sort === "xp" ? b.max - a.max : S.ui.sort === "pct" ? b.xp / b.max - a.xp / a.max : a.priority.localeCompare(b.priority) || b.max - a.max);
  const CP = ["", "low complexity", "medium complexity", "high complexity"];
  const card = (g) => {
    const how = g.kind === "m" ? "metric: " + g.metric_text : g.kind === "m0" ? "metric: " + g.metric_text : "tasks, AI estimate";
    const reached = g.kind === "m" && !g.done && g.max && g.xp >= g.max - 1;
    return `<article class="win goal ${g.done ? "done" : ""}">
      <div class="gh"><span class="pri hud ${g.priority}">${g.priority}</span><span class="tag hud" style="font-size:11px">${g.stats.length ? g.stats.join(" + ") : "level only"}</span>
        <span style="font-size:11px;color:var(--muted)">${CP[g.complexity] || ""}</span><div class="grow"></div><span style="font-size:11px;color:var(--muted)">${esc(g.category)}</span></div>
      <div class="gn">${esc(g.name)}</div>
      <div class="gx"><span>${esc(how)}</span><b class="hud">${fmtN(g.xp)} / ${fmtN(g.max)} XP</b></div>
      <div class="pbar"><div style="width:${Math.max(1.5, 100 * g.xp / g.max).toFixed(1)}%"></div></div>
      ${g.tbd ? `<div class="tbd">Target not defined yet · ¼ value</div>` : ""}
      ${reached ? `<div class="tbd">Target reached</div>` : ""}
      <div class="ga">${g.kind !== "t" && !g.done ? `<button type="button" class="btn small" data-a="measure" data-id="${esc(g.id)}">Update</button>` : ""}
        <button type="button" class="btn small" data-a="complete" data-id="${esc(g.id)}" data-done="${g.done ? 1 : 0}">${g.done ? "Reopen" : "Complete"}</button>
        ${g.deadline ? `<span class="kicker" style="align-self:center">due ${ddmm(g.deadline)}</span>` : ""}</div>
      <details class="full"><summary>Note</summary><p>${esc(g.text)}</p>${g.steps.length ? `<ul>${g.steps.map((s) => `<li>${esc(s.text)}</li>`).join("")}</ul>` : ""}</details>
    </article>`;
  };
  return `<div class="page">
    <div style="display:flex;align-items:flex-end;justify-content:space-between;gap:12px;flex-wrap:wrap">
      <div>${G.next_deadline ? `<div class="kicker hud">Next deadline: ${ddmm(G.next_deadline.date)} · ${esc(G.next_deadline.name)}</div>` : ""}<h1 class="title hud">Season goals</h1></div>
      <label style="font-size:12px;color:var(--muted2);display:flex;gap:8px;align-items:center">Sort by
        <select class="field" data-c="sort" style="height:36px">${[["xp", "XP at stake"], ["pct", "Progress"], ["pri", "Priority"]].map(([k, l]) => `<option value="${k}" ${S.ui.sort === k ? "selected" : ""}>${l}</option>`).join("")}</select></label></div>
    <div class="chips">${cats.map((c) => `<button type="button" class="chip ${S.ui.cat === c ? "on" : ""}" data-a="cat" data-k="${esc(c)}">${esc(c)}</button>`).join("")}
      <span style="width:14px"></span>${["All", "P1", "P2", "P3"].map((c) => `<button type="button" class="chip ${S.ui.pri === c ? "on" : ""}" data-a="pri" data-k="${c}">${c}</button>`).join("")}</div>
    <div class="ggrid">${gl.map(card).join("") || `<div class="empty">—</div>`}</div></div>`;
}

// ------------------------------------------------------------------ Status
function radar(M) {
  const CX = 220, CY = 205, RR = 140, NS = STATS.length;
  const st = Object.fromEntries(M.stats.map((s) => [s.id, s]));
  const pt = (i, r) => { const a = (-90 + 360 * i / NS) * Math.PI / 180; return [CX + r * Math.cos(a), CY + r * Math.sin(a)]; };
  const poly = (fn) => STATS.map((s, i) => pt(i, fn(s)).map((v) => v.toFixed(1)).join(",")).join(" ");
  const frac = (s) => st[s].max ? Math.max(0.03, st[s].xp / st[s].max) : 0;
  const rings = [0.25, 0.5, 0.75, 1].map((f) => `<polygon points="${poly(() => RR * f)}" fill="none" stroke="rgba(79,195,255,0.22)" stroke-width="1"/>`).join("");
  const axes = STATS.map((s, i) => { const e = pt(i, RR); return `<line x1="${CX}" y1="${CY}" x2="${e[0].toFixed(1)}" y2="${e[1].toFixed(1)}" stroke="rgba(79,195,255,0.3)"/>`; }).join("");
  const dots = STATS.map((s, i) => { const q = pt(i, RR * frac(s)); return `<circle cx="${q[0].toFixed(1)}" cy="${q[1].toFixed(1)}" r="4" fill="#fff" style="filter:drop-shadow(0 0 6px #4FC3FF)"/>`; }).join("");
  const labels = STATS.map((s, i) => {
    const l = pt(i, RR + 24), anchor = l[0] > CX + 8 ? "start" : l[0] < CX - 8 ? "end" : "middle";
    const y = l[1] + (l[1] < CY - 20 ? -2 : l[1] > CY + 20 ? 14 : 5);
    return `<text x="${l[0].toFixed(1)}" y="${y.toFixed(1)}" text-anchor="${anchor}" font-family="Rajdhani, sans-serif" font-weight="700" font-size="17" fill="#fff">${keyOf(s)} <tspan fill="#7FD4FF">${st[s].v}</tspan><tspan fill="#5E7299" font-size="13"> /${st[s].cap}</tspan></text>`;
  }).join("");
  return `<svg viewBox="0 0 440 400" width="100%" height="390" role="img" aria-label="Stats radar: ${STATS.map((s) => `${keyOf(s)} ${st[s].v} of ${st[s].cap}`).join(", ")}">
    <defs><radialGradient id="rg" cx="50%" cy="50%" r="50%"><stop offset="0%" stop-color="#BDF0FF" stop-opacity="0.55"/><stop offset="100%" stop-color="#1E6BFF" stop-opacity="0.25"/></radialGradient></defs>
    ${rings}${axes}<polygon points="${poly((s) => RR * frac(s))}" fill="url(#rg)" stroke="#BDF0FF" stroke-width="2" style="filter:drop-shadow(0 0 8px rgba(79,195,255,0.9))"/>${dots}${labels}</svg>`;
}

function statusView() {
  const M = S.ui.hold || S.status, c = M.cls;
  const fl = (s) => (S.ui.flash[s] ? "flash" : "");
  const rows = M.stats.slice().sort((a, b) => b.cap - a.cap).map((s) => `<div class="srow">${svgIcon(s.id, 22)}<span class="k hud">${s.key}</span><span class="n">${s.name}</span>
    <div class="sbar"><div style="width:${(s.max ? 100 * s.xp / s.max : 0).toFixed(1)}%"></div></div>
    <span class="sval hud"><span class="${fl(s.id)}">${s.v}</span> <small>/ ${s.cap}</small></span></div>`).join("");
  let cls = "";
  if (c) {
    const why = c.pure ? `Pure class · ${c.keys[0]} cap ${c.caps[c.keys[0]]}${Object.keys(c.caps)[1] ? ` ≥ 2 × ${Object.keys(c.caps)[1]} cap ${Object.values(c.caps)[1]}` : ""}`
      : `Dual class · ${c.keys.map((k) => `${k} cap ${c.caps[k]}`).join(" + ")}`;
    const next = c.rank < 4 ? `Rank ${ROMAN[c.rank + 1]} · ${c.ranks[c.rank + 1]} at ${RANK_AT[c.rank + 1]}% · now ${(c.f * 100).toFixed(1)}%` : "Max rank";
    cls = `<section class="win box"><span class="boxt hud">[ Class ]</span><div class="clsname hud">${esc(c.name)}</div>
      <div style="font-size:13px;color:var(--muted2)">${why}</div>
      <div class="rankbar"><div style="width:${Math.min(100, c.f * 100).toFixed(1)}%"></div>${[20, 45, 75].map((x) => `<i style="left:${x}%"></i>`).join("")}</div>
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
    <button type="button" class="btn hud" data-a="go" data-k="status" style="height:34px;color:var(--ice)">Full status →</button>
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
    ${p.status === "approved" ? `<div><button type="button" class="btn small" data-a="prop" data-k="undo" data-id="${p.id}">Undo change</button></div>` : ""}
  </div>`;
}

function assistant() {
  const pending = S.status.pending || 0;
  if (!S.ui.asst) {
    const right = S.ui.layout === "side" && window.innerWidth > 900 && S.status.season ? (S.ui.pgOpen ? 326 : 82) : 26;
    return `<button type="button" class="fab hud" data-a="asst" style="right:${right}px">${SPARKLE} Assistant${pending ? `<span class="badge">${pending}</span>` : ""}</button>`;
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
    const jobs = (S.status.jobs || []).map((j) => `<div class="msg-t"><span class="spin"></span>${esc(j.kind.replace("plan_", "Planning the "))} · ${esc(j.detail || "")}</div>`).join("");
    const list = S.props.filter((p) => p.status === "pending");
    body = jobs + (list.length ? list.map(pcard).join("") : jobs ? "" : `<div class="empty">Nothing here.</div>`);
  } else {
    const list = S.props.filter((p) => p.status !== "pending");
    body = list.length ? list.map(pcard).join("") : `<div class="empty">Nothing here.</div>`;
  }
  return `<aside class="win dock" aria-label="Assistant">
    <div class="dh"><span class="hud">[ Assistant ]</span>${S.ui.atab === "chat" && S.chat.length ? `<button type="button" class="btn small" data-a="chatclear">Clear</button>` : ""}<button type="button" class="pgx" data-a="asst" aria-label="Close">×</button></div>
    <div class="tabs" role="tablist">${[["chat", "Chat"], ["prop", `Proposals${pending ? ` (${pending})` : ""}`], ["log", "Log"]].map(([k, l]) => `<button type="button" role="tab" class="hud ${S.ui.atab === k ? "on" : ""}" data-a="atab" data-k="${k}">${l}</button>`).join("")}</div>
    <div class="dbody">${body}</div>
    ${S.ui.atab === "chat" ? `<form class="dfoot" data-f="chat"><textarea id="draft" name="text" aria-label="Message" placeholder="Replan the week, the month, a goal…" rows="1">${esc(S.ui.draft)}</textarea><button class="btn primary hud" ${S.ui.sending ? "disabled" : ""}>Send</button></form>` : ""}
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
        <input id="mval" class="big" name="value" value="${esc(S.ui.mval)}" aria-label="Value" inputmode="decimal" autocomplete="off" data-autofocus>
        ${md.err ? `<span class="err">${esc(md.err)}</span>` : ""}
        <div class="right"><button type="button" class="btn" data-a="mclose">Cancel</button><button class="btn ${md.gold ? "gold" : "primary"} hud">Save</button></div></form></div>`;
    } else if (md.kind === "confirm") {
      out += `<div class="modal" data-a="mclose" data-self="1"><div class="win dialog" role="dialog" aria-modal="true" aria-label="${esc(md.title)}">
        <span class="dt hud">[ ${esc(md.title)} ]</span><p>${esc(md.text)}</p>
        <div class="right"><button type="button" class="btn" data-a="mclose">Cancel</button><button type="button" class="btn primary hud" data-a="mok">${esc(md.ok || "Confirm")}</button></div></div></div>`;
    }
  }
  if (S.ui.diffOpen) out += diffView();
  if (S.ui.toast) out += `<div class="win toast" role="status">${esc(S.ui.toast)}</div>`;
  return out;
}

// ------------------------------------------------------------------ difficulty
const monthYear = (s) => { const d = pday(s); return `${MS[d.getMonth()]} ${d.getFullYear()}`; };

function diffView() {
  const D = S.diff, pick = S.ui.diffPick, cur = S.status.difficulty;
  const by = (m) => !D ? `<span class="spin"></span>` : D.estimating || D.missing ? `<span class="spin"></span>` : m.p1_by ? monthYear(m.p1_by) : "—";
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
  const foot = !cur ? `<button type="button" class="btn dgo ${pick} hud" data-a="dgo" data-plan="1" ${busy}>Start on ${name}</button>`
    : pick === cur ? `<button type="button" class="btn dgo ${pick} hud" data-a="dgo" data-plan="1" ${busy}>Replan on ${name}</button>`
    : `<button type="button" class="btn hud dsw" data-a="dgo" data-plan="0" ${busy}>Switch to ${name}</button><button type="button" class="btn dgo ${pick} hud" data-a="dgo" data-plan="1" ${busy}>Switch and replan</button>`;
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
  plus: () => { S.ui.plus = !S.ui.plus; render(); },
  place: (el) => guard(async () => {
    const R = S.road, u = R.undated.find((x) => x.id === el.dataset.id), g = (S.goals?.goals || []).find((x) => x.id === el.dataset.id);
    const sel = R.months[(S.ui.months || [0])[0]];
    let start = todayStr(); if (sel && sel + "-01" > start) start = sel + "-01";
    const last = R.months[R.months.length - 1], seasonEnd = iso(new Date(+last.slice(0, 4), +last.slice(5, 7), 0));
    let end = (g && g.deadline && g.deadline > start) ? g.deadline : iso(addDays(pday(start), 60));
    if (end > seasonEnd) end = seasonEnd;
    S.ui.plus = false;
    await api("PATCH", `/api/goals/${encodeURIComponent(u.id)}/span`, { start, end });
    S.road = await api("GET", "/api/roadmap"); render();
  }),
  cat: (el) => { S.ui.cat = el.dataset.k; render(); },
  pri: (el) => { S.ui.pri = el.dataset.k; render(); },
  deltask: (el, e) => { e.preventDefault(); guard(async () => { await api("DELETE", `/api/tasks/${el.dataset.id}`); await refresh(); }); },
  measure: (el) => {
    const g = S.goals.goals.find((x) => x.id === el.dataset.id); if (!g) return;
    const fmt = (g.metric || {}).fmt || "n";
    S.ui.mval = showValue(g.current, fmt);
    S.ui.modal = { kind: "measure", goal: g.id, fmt, title: g.name, gold: g.gold }; render();
  },
  gold: () => {
    const gd = S.status.gold; if (!gd) return;
    S.ui.mval = gd.value == null ? "" : String(Math.round(gd.value));
    S.ui.modal = { kind: "measure", goal: gd.goal_id, fmt: "eur", title: "Gold", gold: true }; render();
  },
  complete: (el) => {
    const g = S.goals.goals.find((x) => x.id === el.dataset.id); if (!g) return;
    const reopen = el.dataset.done === "1";
    S.ui.modal = { kind: "confirm", title: reopen ? "Reopen" : "Complete", text: g.name, ok: reopen ? "Reopen" : "Complete", run: async (btn) => {
      const before = S.status;
      const r = await api("POST", `/api/goals/${encodeURIComponent(g.id)}/complete`, { completed: !reopen });
      S.goals = await api("GET", "/api/goals");
      earn(btn, before, r.status);
    } };
    render();
  },
  mclose: (el, e) => { if (el.dataset.self && e.target !== el) return; S.ui.modal = null; render(); },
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
      toast(r.plan_job && r.plan_job.job ? "Imported · the season plan is being prepared" : "Imported");
      if (r.choose_difficulty) S.ui.diffSkip = false;
    }
    catch (e) { S.ui.impErr = e.message; }
    S.ui.impBusy = ""; S.road = null; S.goals = null; await refresh();
  }),
  dpick: (el) => { S.ui.diffPick = el.dataset.k; render(); },
  dclose: () => { S.ui.diffOpen = false; S.ui.diffSkip = true; render(); },
  diff: () => guard(openDiff),
  dgo: (el) => guard(async () => {
    S.ui.diffBusy = true; render();
    try {
      const r = await api("POST", "/api/difficulty", { mode: S.ui.diffPick, plan: el.dataset.plan === "1" });
      S.ui.diffOpen = false;
      toast(r.plan_job && r.plan_job.job ? `${MODES[S.ui.diffPick].name} · the season plan is being prepared` : r.plan_job && r.plan_job.error ? r.plan_job.error : `Difficulty: ${MODES[S.ui.diffPick].name}`);
    } finally { S.ui.diffBusy = false; }
    S.road = null; await refresh();
  }),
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

async function enablePush() {
  const reg = await navigator.serviceWorker.ready;
  if ((await Notification.requestPermission()) !== "granted") return toast("Notifications blocked");
  const { key } = await api("GET", "/api/push/key");
  const raw = atob(key.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - key.length % 4) % 4));
  const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: Uint8Array.from(raw, (c) => c.charCodeAt(0)) });
  const r = await api("POST", "/api/push/subscribe", sub.toJSON());
  toast(`Notifications on · ${r.devices} device(s)`);
}

document.addEventListener("click", (e) => {
  if (e.target.closest("[data-bar]")) return;
  const el = e.target.closest("[data-a]");
  if (!el) { if (S.ui.plus && !e.target.closest(".plus")) { S.ui.plus = false; render(); } return; }
  const fn = A[el.dataset.a];
  if (fn) fn(el, e);
});

document.addEventListener("change", (e) => {
  const el = e.target, c = el.dataset && el.dataset.c;
  if (!c) return;
  if (c === "task") {
    const before = S.status, done = el.checked;
    guard(async () => {
      const r = await api("POST", `/api/tasks/${el.dataset.id}/done`, { done });
      await loadScreen();
      if (done) earn(el, before, r.status); else { S.status = { ...S.status, ...r.status }; render(); }
    });
  } else if (c === "mile") {
    guard(async () => { await api("POST", `/api/milestones/${el.dataset.id}/done`, { done: el.checked }); await loadScreen(); render(); });
  } else if (c === "sort") { S.ui.sort = el.value; render(); }
  else if (c === "impok") { S.ui.impOk = el.checked; render(); }
});

document.addEventListener("input", (e) => {
  if (e.target.id === "draft") { S.ui.draft = e.target.value; e.target.style.height = "40px"; e.target.style.height = Math.min(140, e.target.scrollHeight) + "px"; }
  if (e.target.id === "qa") S.ui.qa = e.target.value;
  if (e.target.id === "mval") S.ui.mval = e.target.value;
});

document.addEventListener("keydown", (e) => {
  if (e.target.id === "draft" && e.key === "Enter" && !e.shiftKey) { e.preventDefault(); e.target.form.requestSubmit(); }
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
    S.ui.qa = "";
    return guard(async () => { await api("POST", "/api/tasks", { text, day: S.today ? S.today.date : undefined }); await refresh(); });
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
    const ghost = ghostOf(f.querySelector("button:not([type=button])"));
    S.ui.modal = null; render();
    return guard(async () => {
      const before = S.status;
      const r = await api("POST", `/api/goals/${encodeURIComponent(md.goal)}/measure`, { value: v });
      if (S.screen === "goals") S.goals = await api("GET", "/api/goals");
      earn(ghost, before, r.status);
    });
  }
});

document.addEventListener("pointerdown", (e) => { if (e.target.closest("[data-bar]")) barDown(e); });
document.addEventListener("pointermove", barMove);
document.addEventListener("pointerup", barUp);
document.addEventListener("visibilitychange", () => { if (!document.hidden && S.status) guard(() => refresh()); });
window.addEventListener("resize", () => { clearTimeout(window.__rz); window.__rz = setTimeout(render, 150); });

// polling while a plan is being prepared or the assistant is open
setInterval(() => {
  if (!S.status || document.hidden || S.ui.hold || S.ui.lvQueue.length || drag) return;
  if ((S.status.jobs && S.status.jobs.length) || S.ui.asst) guard(async () => { await loadStatus(); if (S.ui.asst && !S.ui.sending) await loadAssistant(); render(); });
  if (S.ui.diffOpen && S.diff && (S.diff.estimating || S.diff.missing)) guard(async () => { S.diff = await api("GET", "/api/difficulty"); render(); });
}, 12000);

// tooltips of the roadmap steps: [data-tip] shows its text near the pointer
function showTip(el, x, y) {
  let t = document.getElementById("tip");
  if (!t) { t = document.createElement("div"); t.id = "tip"; t.className = "win tip"; t.setAttribute("role", "tooltip"); document.body.appendChild(t); }
  t.innerHTML = el.dataset.tip;
  t.style.display = "block";
  const w = t.offsetWidth, h = t.offsetHeight;
  t.style.left = Math.max(8, Math.min(window.innerWidth - w - 8, x + 12)) + "px";
  t.style.top = (y + h + 24 > window.innerHeight ? y - h - 12 : y + 16) + "px";
}
function hideTip() { const t = document.getElementById("tip"); if (t) t.style.display = "none"; }
document.addEventListener("pointermove", (e) => {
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
