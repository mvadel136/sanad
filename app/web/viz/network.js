import { el, fmtNum, strings, reducedMotion, tooltip, relCenter, tableView, figure, actName, onceInView } from "./lib.js";
import { actNo } from "../fmt.js";

const COLOR = { law: "var(--viz-s1)", decree: "var(--viz-s2)", other: "var(--viz-s3)" };
const kindOf = (type) => (type === "loi" || type === "ordonnance" ? "law" : type === "décret" ? "decree" : "other");
function rng(seed) { return () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }

export function renderNetwork(container, data, { lang = "ar", t, href = (id) => `#/act/${encodeURIComponent(id)}` } = {}) {
  const S = strings(lang, t), N = S.net;
  const { fig, plot, cap } = figure(container, { title: N.title, def: N.def, cls: "viz-net" });
  const lg = el("ul", { class: "viz-legend" }, fig); fig.insertBefore(lg, plot);
  const kinds = new Set(data.nodes.map((n) => kindOf(n.type)));
  for (const k of ["law", "decree", "other"]) if (kinds.has(k)) { const li = el("li", {}, lg); el("i", { class: "dot", style: `background:${COLOR[k]}` }, li); li.append(N.types[k]); }
  { const li = el("li", {}, lg); el("i", { class: "line thick", style: "background:var(--viz-edge-change)" }, li); li.append(N.change); }
  { const li = el("li", {}, lg); el("i", { class: "line", style: "background:var(--viz-edge-ref)" }, li); li.append(N.ref); }
  const tip = tooltip(plot);

  const tidy = (t) => { let x = String(t || "").split(/\.\s/)[0].replace(/[\s.,;:‘’'`´"«»|_\-–…]+$/u, "").trim(); if (x.length >= 125) x = x.replace(/\s+\S*$/, "") + " …"; return x; };
  const nodes = data.nodes.map((n) => ({ ...n, title: tidy(n.title), kind: kindOf(n.type), vx: 0, vy: 0 }));
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const edges = data.edges.filter((e) => byId[e.a] && byId[e.b]).map((e) => ({ ...e, s: byId[e.a], t: byId[e.b] }));
  const adj = new Map(nodes.map((n) => [n, new Set()]));
  for (const e of edges) { adj.get(e.s).add(e.t); adj.get(e.t).add(e.s); }
  const mx = Math.max(...nodes.map((n) => n.cited_by || 0), 1);

  const W = Math.max(300, Math.round(plot.clientWidth || 640));
  const wide = W >= 600, H = wide ? Math.round(Math.min(600, W * 0.62)) : Math.round(W * 1.28);
  const dw = wide ? data.height : data.width, dh = wide ? data.width : data.height;
  const sc = Math.min((W - 40) / dw, (H - 40) / dh), ox = (W - dw * sc) / 2, oy = (H - dh * sc) / 2;
  const k = Math.max(0.8, Math.min(1.5, sc));
  for (const n of nodes) {
    const [x, y] = wide ? [n.y, n.x] : [n.x, n.y];
    n.ax = ox + x * sc; n.ay = oy + y * sc;
    n.r = (3.5 + 13 * Math.sqrt((n.cited_by || 0) / mx)) * k;
  }

  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "group", "aria-label": `${N.title}. ${N.def}` });
  plot.prepend(svg);
  const gE = el("g", {}, svg), gF = el("g", {}, svg), gN = el("g", {}, svg);
  for (const e of edges.sort((a, b) => (a.kind === "change") - (b.kind === "change"))) {
    e.line = el("line", { class: e.kind === "change" ? "change" : "ref" }, gE);
    if (e.kind === "change") e.flow = el("line", { class: "flow" }, gF);
  }
  const order = [...nodes].sort((a, b) => (b.cited_by || 0) - (a.cited_by || 0));
  for (const n of [...nodes].sort((a, b) => (a.cited_by || 0) - (b.cited_by || 0))) {
    const name = actName(n.type, n.number, n.year, S);
    n.name = name;
    const nch = edges.filter((e) => e.kind === "change" && (e.s === n || e.t === n)).length, nrf = adj.get(n).size - nch;
    n.nch = nch; n.nrf = Math.max(0, edges.filter((e) => e.kind === "ref" && (e.s === n || e.t === n)).length);
    const a = el("a", { class: "node", href: href(n.id), tabindex: -1, "aria-label": `${name}. ${n.title || ""}. ${N.citedBy(fmtNum(n.cited_by || 0, lang))}` }, gN);
    n.pulse = el("circle", { class: "pulse", r: n.r + 2 }, a);
    el("circle", { class: "hit", r: Math.max(12, n.r + 4) }, a);
    el("circle", { class: "m", r: n.r, fill: COLOR[n.kind] }, a);
    el("circle", { class: "ring", r: n.r + 3.5 }, a);
    if (n.hub) el("text", { y: -n.r - 4, "text-anchor": "middle", class: "halo", dir: "ltr" }, a, actNo(n.number, n.year));
    n.g = a;
  }
  order[0].g.setAttribute("tabindex", 0);

  const paint = () => {
    for (const e of edges) {
      for (const L of e.flow ? [e.line, e.flow] : [e.line]) {
        L.setAttribute("x1", e.s.x.toFixed(1)); L.setAttribute("y1", e.s.y.toFixed(1));
        L.setAttribute("x2", e.t.x.toFixed(1)); L.setAttribute("y2", e.t.y.toFixed(1));
      }
    }
    for (const n of nodes) n.g.setAttribute("transform", `translate(${n.x.toFixed(1)} ${n.y.toFixed(1)})`);
  };

  let alpha = 1, raf = 0;
  const tick = () => {
    for (const n of nodes) { n.vx += (n.ax - n.x) * 0.045 * alpha; n.vy += (n.ay - n.y) * 0.045 * alpha; }
    for (const e of edges) {
      const L = (e.kind === "change" ? 26 : 40) * k + e.s.r + e.t.r;
      let dx = e.t.x - e.s.x, dy = e.t.y - e.s.y, d = Math.hypot(dx, dy) || 1;
      const f = ((d - L) / d) * 0.12 * alpha; dx *= f; dy *= f;
      e.t.vx -= dx * 0.5; e.t.vy -= dy * 0.5; e.s.vx += dx * 0.5; e.s.vy += dy * 0.5;
    }
    for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j];
      let dx = b.x - a.x, dy = b.y - a.y, d2 = dx * dx + dy * dy || 0.01, d = Math.sqrt(d2);
      if (d < 110 * k) { const f = (-34 * k * k * alpha) / d2; a.vx += dx * f; a.vy += dy * f; b.vx -= dx * f; b.vy -= dy * f; }
      const min = a.r + b.r + 3;
      if (d < min) { const p = ((min - d) / d) * 0.5; a.x -= dx * p; a.y -= dy * p; b.x += dx * p; b.y += dy * p; }
    }
    for (const n of nodes) {
      if (n.fx != null) { n.x = n.fx; n.y = n.fy; n.vx = n.vy = 0; continue; }
      n.vx *= 0.58; n.vy *= 0.58; n.x += n.vx; n.y += n.vy;
      n.x = Math.max(n.r + 2, Math.min(W - n.r - 2, n.x)); n.y = Math.max(n.r + 14, Math.min(H - n.r - 2, n.y));
    }
    alpha *= 0.982;
  };
  const loop = () => { tick(); paint(); if (alpha > 0.004) raf = requestAnimationFrame(loop); else raf = 0; };
  const heat = (a) => { alpha = Math.max(alpha, a); if (!raf && !reducedMotion()) raf = requestAnimationFrame(loop); };
  const bloom = () => {
    const R = rng(7);
    for (const n of nodes) { const th = R() * Math.PI * 2, rr = R() * 18; n.x = W / 2 + Math.cos(th) * rr; n.y = H / 2 + Math.sin(th) * rr; n.vx = n.vy = 0; }
    alpha = 1; paint(); heat(1);
  };
  if (reducedMotion()) { for (const n of nodes) { n.x = n.ax; n.y = n.ay; } alpha = 0.6; while (alpha > 0.004) tick(); paint(); }
  else { for (const n of nodes) { n.x = W / 2; n.y = H / 2; } paint(); onceInView(svg, bloom, 0.3); }

  let curNode = null, lastPointer = "mouse";
  const touchUI = () => lastPointer === "touch" || matchMedia("(hover: none)").matches;
  const chainOf = (n0) => {
    const seen = new Set([n0]), q = [n0];
    while (q.length) { const n = q.shift(); for (const e of edges) if (e.kind === "change") for (const [p, o] of [[e.s, e.t], [e.t, e.s]]) if (p === n && !seen.has(o)) { seen.add(o); q.push(o); } }
    return [...seen].sort((a, b) => String(a.date).localeCompare(String(b.date)));
  };
  const focusOn = (n, fromKey) => {
    curNode = n;
    fig.classList.add("focus");
    for (const m of nodes) m.g.classList.toggle("nb", m === n || adj.get(n).has(m));
    for (const e of edges) { const on = e.s === n || e.t === n; e.line.classList.toggle("nb", on); e.flow?.classList.toggle("nb", on); }
    const chain = chainOf(n);
    if (chain.length > 1 && !reducedMotion()) chain.forEach((m, i) => { m.pulse.classList.remove("go"); void m.pulse.getBBox(); m.pulse.style.setProperty("--d", `${i * 0.2}s`); m.pulse.classList.add("go"); });
    const [px, py] = relCenter(plot, n.g.querySelector(".m"));
    tip.show(px, py, n.name, [
      { value: N.citedBy(fmtNum(n.cited_by || 0, lang)) },
      { value: N.links(fmtNum(n.nch, lang), fmtNum(n.nrf, lang)) },
    ].filter((r) => r.value && !/^\s*(dans ce réseau|in this network|في هذه الشبكة)$/.test(r.value)), [n.title || "", touchUI() ? N.openTouch : N.open].filter(Boolean).join(" · "));
  };
  const blurAll = () => { curNode = null; fig.classList.remove("focus"); for (const m of nodes) m.g.classList.remove("nb"); for (const e of edges) { e.line.classList.remove("nb"); e.flow?.classList.remove("nb"); } tip.hide(); };

  const toSvg = (ev) => { const r = svg.getBoundingClientRect(); return [(ev.clientX - r.left) * W / r.width, (ev.clientY - r.top) * H / r.height]; };
  let drag = null;
  for (const n of nodes) {
    const g = n.g;
    g.addEventListener("pointerenter", () => { if (!drag) focusOn(n); });
    g.addEventListener("pointerleave", () => { if (!drag && document.activeElement !== g) blurAll(); });
    g.addEventListener("focus", () => { nodes.forEach((m) => m.g.setAttribute("tabindex", m === n ? 0 : -1)); focusOn(n, true); });
    g.addEventListener("blur", () => { if (!drag) blurAll(); });
    g.addEventListener("pointerdown", (ev) => {
      lastPointer = ev.pointerType || "mouse";
      if (ev.button !== 0) return;
      const [x, y] = toSvg(ev); drag = { n, x0: x, y0: y, moved: false, id: ev.pointerId };
      g.setPointerCapture(ev.pointerId);
    });
    g.addEventListener("pointermove", (ev) => {
      if (!drag || drag.n !== n) return;
      const [x, y] = toSvg(ev);
      if (!drag.moved && Math.hypot(x - drag.x0, y - drag.y0) < 4) return;
      drag.moved = true; n.fx = Math.max(n.r, Math.min(W - n.r, x)); n.fy = Math.max(n.r, Math.min(H - n.r, y));
      if (reducedMotion()) { n.x = n.fx; n.y = n.fy; paint(); } else heat(0.35);
      focusOn(n);
    });
    const end = () => { if (!drag || drag.n !== n) return; n.fx = n.fy = null; n.ax = n.x; n.ay = n.y;
      const moved = drag.moved; drag = null; if (moved) { g.dataset.dragged = "1"; heat(0.2); } };
    g.addEventListener("pointerup", end); g.addEventListener("pointercancel", end);
    g.addEventListener("click", (ev) => {
      if (g.dataset.dragged) { ev.preventDefault(); delete g.dataset.dragged; return; }
      if ((ev.pointerType || lastPointer) === "touch" && g.dataset.armed !== "1") {
        ev.preventDefault(); nodes.forEach((m) => delete m.g.dataset.armed); g.dataset.armed = "1"; focusOn(n);
      }
    });
    g.addEventListener("keydown", (ev) => {
      const dir = { ArrowRight: [1, 0], ArrowLeft: [-1, 0], ArrowDown: [0, 1], ArrowUp: [0, -1] }[ev.key];
      if (ev.key === "Escape") { blurAll(); return; }
      if (!dir) return;
      ev.preventDefault();
      let best = null, bs = Infinity;
      for (const m of nodes) {
        if (m === n) continue;
        const dx = m.x - n.x, dy = m.y - n.y, along = dx * dir[0] + dy * dir[1];
        if (along <= 0) continue;
        const across = Math.abs(dx * dir[1] - dy * dir[0]), s = along + across * 2.2;
        if (s < bs) { bs = s; best = m; }
      }
      if (best) best.g.focus();
    });
  }

  const bar = el("div", { class: "viz-net-bar" }, fig);
  el("p", { class: "viz-net-hint" }, bar, matchMedia("(hover: none)").matches ? N.hintTouch : N.hint);
  if (!reducedMotion()) { const b = el("button", { type: "button", class: "viz-btn" }, bar, S.replay); b.addEventListener("click", () => { for (const n of nodes) { n.ax = n.ax0; n.ay = n.ay0; } bloom(); }); }
  for (const n of nodes) { n.ax0 = n.ax; n.ay0 = n.ay; }

  const sc2 = el("div", { class: "viz-table-scroll" });
  const tv = tableView(fig, S.table, N.tableHead, order.map((n) => [{ text: `${n.name} ${n.title ? "· " + n.title : ""}`, href: href(n.id) }, fmtNum(n.cited_by || 0, lang), fmtNum(adj.get(n).size, lang)]));
  tv.append(sc2); sc2.append(tv.querySelector("table"));
  fig.appendChild(cap);
  return { destroy() { cancelAnimationFrame(raf); } };
}
