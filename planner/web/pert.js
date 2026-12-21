// Roadmap, PERT view: the goals and what each one waits for, on a canvas to move and zoom.
// Loaded before app.js, whose helpers (S, api, esc, render...) it uses when it runs.
"use strict";

const PW = 300, PH = 88, PCOL = 480, PROW = 104;
const pert = { pts: new Map(), from: null, moved: false, org: null, key: "" };

// where the goals stand: linked ones in columns by what they wait for, the others in a group on the right
function pertLayout(nodes) {
  const M = Object.fromEntries(nodes.map((n) => [n.id, { ...n, next: [] }]));
  nodes.forEach((n) => n.deps.forEach((d) => { if (M[d]) M[d].next.push(n.id); }));
  const linked = nodes.filter((n) => M[n.id].deps.length || M[n.id].next.length), seen = new Set(), depth = {};
  const deep = (id) => depth[id] ?? (depth[id] = Math.max(0, ...M[id].deps.map((d) => deep(d) + 1)));
  let y = 0, w = 0;
  linked.forEach((n) => {
    if (seen.has(n.id)) return;
    const group = [], queue = [n.id];
    while (queue.length) { const id = queue.pop(); if (seen.has(id)) continue; seen.add(id); group.push(M[id]); queue.push(...M[id].deps, ...M[id].next); }
    const cols = [];
    group.forEach((m) => { const c = deep(m.id); (cols[c] = cols[c] || []).push(m); });
    const tall = Math.max(...cols.map((c) => (c ? c.length : 0)));
    cols.forEach((c, i) => {
      c.sort((a, b) => (a.start || "").localeCompare(b.start || "") || a.name.localeCompare(b.name));
      c.forEach((m, k) => { m.x = i * PCOL; m.y = y + (k + (tall - c.length) / 2) * PROW; });
      w = Math.max(w, i * PCOL + PW);
    });
    y += tall * PROW + 30;
  });
  const free = nodes.filter((n) => !seen.has(n.id)).map((n) => M[n.id]).sort((a, b) => (a.start || "").localeCompare(b.start || ""));
  let box = null, h = Math.max(0, y - 46);
  if (free.length) {
    const rows = Math.max(1, Math.min(free.length, Math.max(5, Math.floor((h - 70) / PROW) + 1))), n = Math.ceil(free.length / rows), x = w ? w + 120 : 0;
    free.forEach((m, k) => { m.x = x + 20 + Math.floor(k / rows) * (PW + 40); m.y = 50 + (k % rows) * PROW; });
    box = { x, w: n * (PW + 40), h: 50 + rows * PROW + 4 };
    w = x + box.w; h = Math.max(h, box.h);
  }
  return { M, w: w + 22, h, box };
}

const pState = () => S.ui.pert;
const fixed = (n) => n.type === "tracked" || n.type === "checklist";
const pSlack = (n) => (n.late ? (n.end ? `${plural(-n.slack, "day")} late` : "Out of reach") : fixed(n) ? `Due ${ddmm(n.deadline)}`
  : n.slack == null ? "" : n.slack <= 0 ? "Critical" : `Slack ${plural(n.slack, "day")}`);
const pCurve = (a, b) => { const d = Math.max(50, Math.abs(b.x - a.x) / 2); return `M${a.x} ${a.y} C${a.x + d} ${a.y} ${b.x - d} ${b.y} ${b.x} ${b.y}`; };
const pOut = (m) => ({ x: m.x + PW + 10, y: m.y + PH / 2 }), pIn = (m) => ({ x: m.x - 4, y: m.y + PH / 2 });
const pLayer = (v) => `transform:translate(${v.x}px,${v.y}px) scale(${v.k})`;
const pGrid = (v) => `background-size:${32 * v.k}px ${32 * v.k}px;background-position:${v.x}px ${v.y}px`;

function pertView(R) {
  const P = pState(), L = pertLayout(R.nodes), M = L.M, v = P.v || { x: 24, y: 24, k: 0.7 };
  pert.L = L;
  const links = R.nodes.flatMap((n) => n.deps.filter((d) => M[d]).map((d) => [d, n.id]));
  const edges = links.map(([a, b]) => {
    const A = pOut(M[a]), B = pIn(M[b]), id = a + "," + b, on = P.cut === id, gap = M[a].end && M[b].start && !fixed(M[b]) ? daysBetween(M[a].end, M[b].start) : 9;
    const c = on ? "#fff" : gap <= 1 ? "#FFC861" : "#4FC3FF", d = pCurve(A, { x: B.x - 8, y: B.y });
    return `<g><path d="${d}" fill="none" stroke="${c}" stroke-width="${on ? 5 : gap <= 1 ? 4 : 2}"/><path d="M${B.x - 12} ${B.y - 7} L${B.x} ${B.y} L${B.x - 12} ${B.y + 7} Z" fill="${c}"/>
      <path class="pe" d="${d}" data-a="plink" data-id="${esc(id)}"/></g>`;
  }).join("");
  const crit = (n) => n.crit || (!fixed(n) && n.slack != null && n.slack <= 0 && !n.late);
  const nodes = Object.values(M).map((n) => `<div class="pn" style="left:${n.x}px;top:${n.y}px"><button type="button" class="pnb ${crit(n) ? "crit" : ""} ${P.sel === n.id ? "on" : ""}" data-a="pnode" data-id="${esc(n.id)}" aria-pressed="${P.sel === n.id}" style="--p:${Math.round(100 * n.pct)}%">
      <span class="pnn"><b class="hud">${n.priority}</b> ${esc(n.name)}</span><span>${ddmm(n.start)} → ${ddmm(n.end) || "—"}</span><span class="ps ${n.late ? "bad" : crit(n) ? "gd" : ""}">${pSlack(n)}</span></button>
      <span class="pdot" data-link="${esc(n.id)}" title="Drag to link"><i></i></span></div>`).join("");
  const cut = P.cut && links.find((e) => e.join() === P.cut);
  const bin = !cut ? "" : `<button type="button" class="pbin" data-a="punlink" aria-label="Remove link" title="Remove link" style="left:${(pOut(M[cut[0]]).x + pIn(M[cut[1]]).x) / 2 - 22}px;top:${(pOut(M[cut[0]]).y + pIn(M[cut[1]]).y) / 2 - 22}px"><svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/></svg></button>`;
  return `<div class="pertbox" id="pertbox" style="${pGrid(v)}"><div class="player" style="width:${L.w}px;height:${L.h}px;${pLayer(v)}">
      ${L.box ? `<div class="pfree hud" style="left:${L.box.x}px;top:0;width:${L.box.w}px;height:${L.box.h}px">Not linked</div>` : ""}
      <svg aria-hidden="true" width="10" height="10">${edges}<path id="pghost" d="M0 0" fill="none" stroke="#BDF0FF" stroke-width="3" stroke-dasharray="8 6"/></svg>${nodes}${bin}</div>
    <div class="pzoom"><button type="button" data-a="pzoom" data-k="0.8" aria-label="Zoom out">−</button><span id="ppct">${Math.round(v.k * 100)}%</span><button type="button" data-a="pzoom" data-k="1.25" aria-label="Zoom in">+</button><button type="button" class="pf" data-a="pfit">Fit</button></div></div>
    <div id="ppanel">${P.sel && M[P.sel] ? pertPanel(M[P.sel], M) : ""}</div>`;
}

function pertPanel(n, M) {
  const k = (l, v, c = "") => `<div>${l}<br><b class="hud ${c}">${v}</b></div>`;
  const row = (id, b) => `<button type="button" class="lr" data-a="pnode" data-id="${esc(id)}"><span>${esc(M[id].name)}</span><span>${b}</span></button>`;
  const list = (t, rows) => (rows.length ? `<div class="lst"><h3 class="hud">${t}</h3>${rows.join("")}</div>` : "");
  const work = n.type === "planned" || n.type === "challenge";
  return `<section class="win ppan"><div class="row"><span class="pri hud ${n.priority}">${n.priority}</span><h2 class="hud mt grow">${esc(n.name)}</h2><button type="button" class="linkb" data-a="goal" data-id="${esc(n.id)}">Open goal ›</button></div>
    <div class="mk">${k("Starts", ddmm(n.start) || "—")}${work ? k("Expected end", ddmm(n.end) || "—", n.late ? "dn" : "") : ""}${k("Deadline", ddmm(n.deadline) || "—")}${work && n.slack != null ? k("Slack", n.late ? `${plural(-n.slack, "day")} late` : plural(Math.max(0, n.slack), "day"), n.late ? "dn" : n.slack <= 0 ? "gd" : "") : ""}${n.count_of ? k("Steps", `${n.count_of.steps} / ${n.count_of.of}`) : ""}${n.hours ? k("Hours", `${num1(n.used || 0)} / ${num1(n.hours)}`) : ""}</div>
    <div class="plists">${list("Depends on", n.deps.filter((d) => M[d]).map((d) => row(d, `ends ${ddmm(M[d].end) || "—"}`)))}${list("Unlocks", n.next.map((d) => row(d, `starts ${ddmm(M[d].start) || "—"}`)))}</div></section>`;
}

// ------------------------------------------------------------------ moving and zooming, without drawing the page again
const pBox = () => document.getElementById("pertbox");
function pShow() {
  const b = pBox(), v = pState().v; if (!b || !v) return;
  b.style.backgroundSize = `${32 * v.k}px ${32 * v.k}px`; b.style.backgroundPosition = `${v.x}px ${v.y}px`;
  b.querySelector(".player").style.transform = `translate(${v.x}px,${v.y}px) scale(${v.k})`;
  document.getElementById("ppct").textContent = Math.round(v.k * 100) + "%";
}
function pFit() {
  const b = pBox(), L = pert.L; if (!b || !L || !b.clientWidth) return;
  const w = b.clientWidth, h = b.clientHeight, k = Math.min(1, Math.max(0.15, Math.min((w - 48) / L.w, (h - 48) / L.h)));
  pState().v = { k, x: (w - L.w * k) / 2, y: (h - L.h * k) / 2 }; pShow();
}
function pZoom(f, cx, cy) {
  const v = pState().v, k = Math.min(2, Math.max(0.15, v.k * f)), q = k / v.k;
  pState().v = { k, x: cx - (cx - v.x) * q, y: cy - (cy - v.y) * q }; pShow();
}
const pAt = (e) => { const r = pBox().getBoundingClientRect(), v = pState().v; return { x: (e.clientX - r.left - v.x) / v.k, y: (e.clientY - r.top - v.y) / v.k }; };
// after every drawing of the page: the first view, or a new one when the links changed the layout
function pertAfter() {
  if (!pBox()) return;
  const key = `${pert.L.w}x${pert.L.h}x${pBox().clientWidth}`;
  if (!pState().v || pert.key !== key) { pert.key = key; pFit(); }
}

async function pLink(a, b, on) {
  const M = pert.L.M;
  S.road = await api("POST", gurl(b, "/deps"), { dep: a, on }); S.ui.pert.cut = null;
  toast(on ? `${M[b].name} now waits for ${M[a].name}` : "Link removed", async () => { S.road = await api("POST", gurl(b, "/deps"), { dep: a, on: !on }); });
}

const PA = {
  rview: (el) => { S.ui.rview = el.dataset.k; ls.setItem("sys-rview", S.ui.rview); pert.key = ""; render(); },
  pzoom: (el) => { const b = pBox(); pZoom(+el.dataset.k, b.clientWidth / 2, b.clientHeight / 2); },
  pfit: () => pFit(),
  pnode: (el) => { if (pert.moved) return; S.ui.pert.sel = el.dataset.id; S.ui.pert.cut = null; render(); setTimeout(() => { const p = document.getElementById("ppanel"); if (p) p.scrollIntoView({ behavior: "smooth", block: "nearest" }); }, 40); },
  plink: (el) => { if (pert.moved) return; S.ui.pert.cut = S.ui.pert.cut === el.dataset.id ? null : el.dataset.id; render(); },
  punlink: () => { const [a, b] = S.ui.pert.cut.split(","); guard(() => pLink(a, b, false)); },
};

document.addEventListener("pointerdown", (e) => {
  const b = e.target.closest && e.target.closest("#pertbox");
  pert.moved = false;
  if (!b || e.target.closest(".pzoom,.pbin")) return;
  const dot = e.target.closest("[data-link]");
  if (dot) { pert.from = dot.dataset.link; b.setPointerCapture(e.pointerId); e.preventDefault(); return; }
  pert.pts.set(e.pointerId, { x: e.clientX, y: e.clientY }); pert.org = { x: e.clientX, y: e.clientY };
});
document.addEventListener("pointermove", (e) => {
  if (!pBox()) return;
  if (pert.from) { const g = document.getElementById("pghost"); if (g) g.setAttribute("d", pCurve(pOut(pert.L.M[pert.from]), pAt(e))); return; }
  const o = pert.pts.get(e.pointerId); if (!o) return;
  if (e.pointerType === "mouse" && !e.buttons) { pert.pts.clear(); return; }
  if (!pert.moved && pert.pts.size === 1 && Math.hypot(e.clientX - pert.org.x, e.clientY - pert.org.y) < 5) return;
  if (!pert.moved) { pert.moved = true; try { pBox().setPointerCapture(e.pointerId); } catch { /* */ } }
  const now = { x: e.clientX, y: e.clientY };
  if (pert.pts.size === 2) {
    const other = [...pert.pts].find(([id]) => id !== e.pointerId)[1], r = pBox().getBoundingClientRect(), D = (a) => Math.hypot(a.x - other.x, a.y - other.y);
    pZoom(D(now) / Math.max(1, D(o)), (now.x + other.x) / 2 - r.left, (now.y + other.y) / 2 - r.top);
  } else { const v = pState().v; pState().v = { ...v, x: v.x + now.x - o.x, y: v.y + now.y - o.y }; pShow(); }
  pert.pts.set(e.pointerId, now);
});
function pUp(e) {
  pert.pts.delete(e.pointerId);
  const a = pert.from; pert.from = null;
  if (!a || !pBox()) return;
  pert.moved = true;
  document.getElementById("pghost").setAttribute("d", "M0 0");
  if (e.type === "pointercancel") return;
  const p = pAt(e), t = Object.values(pert.L.M).find((m) => p.x >= m.x - 20 && p.x <= m.x + PW + 20 && p.y >= m.y - 6 && p.y <= m.y + PH + 6);
  if (t && t.id !== a && !t.deps.includes(a)) guard(() => pLink(a, t.id, true));
}
document.addEventListener("pointerup", pUp);
document.addEventListener("pointercancel", pUp);
document.addEventListener("wheel", (e) => {
  const b = e.target.closest && e.target.closest("#pertbox"); if (!b) return;
  e.preventDefault();
  const r = b.getBoundingClientRect(); pZoom(Math.exp(-e.deltaY * 0.0015), e.clientX - r.left, e.clientY - r.top);
}, { passive: false });
