import { DS, sectorName, subjectName, NO_RULE, UNCLASSIFIED_SECTOR, AR_TEXT_FORMS } from "./dsStrings.js";
import { fmtNum, fmtDate, frFix, ltr, actName, textLang } from "../fmt.js";
import { arCount, actHref } from "../core.js";

const NS = "http://www.w3.org/2000/svg";
const AR = /[؀-ۿ]/;
const V = (st, k) => (st.ds || {})[k];

function fmtr(lang, st) {
  const first = +(st.totals && st.totals.first_year) || 0;
  const iso = (s) => (lang === "ar" ? ltr(s) : String(s));
  const num = (v) => fmtNum(v, lang);
  const pc = (v) => (lang === "en" ? num(v) + "%" : num(v) + " %");
  const n = (v) => iso(num(v)), p = (v) => iso(pc(v));
  const ar = (v, forms) => arCount(v, n(v), forms);
  const texts = (v) => (lang === "ar" ? ar(v, AR_TEXT_FORMS) : lang === "fr" ? `${n(v)} texte${v >= 2 ? "s" : ""}` : `${n(v)} text${v === 1 ? "" : "s"}`);
  const part = (d) => first > d && first < d + 10;
  const dec = (d) => (part(d) ? String(first) : lang === "en" ? `${d}s` : String(d));
  const decL = (d) => (part(d) ? iso(String(first)) : lang === "en" ? `${d}s` : iso(`${d}–${d + 9}`));
  const T = (s) => (lang === "fr" ? frFix(s) : s);
  return { lang, iso, num, pc, n, p, ar, texts, dec, decL, date: (s) => fmtDate(s, lang), T };
}

function svgEl(tag, attrs, parent) {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) if (v !== undefined && v !== null) n.setAttribute(k, v);
  if (parent) parent.appendChild(n);
  return n;
}
function h(tag, attrs, parent, text) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) if (v !== undefined && v !== null) n.setAttribute(k, v);
  if (text !== undefined) n.textContent = text;
  if (parent) parent.appendChild(n);
  return n;
}
function txt(parent, x, y, s, attrs = {}) {
  const n = svgEl("text", { x, y, ...attrs }, parent);
  n.textContent = s;
  if (AR.test(s)) {
    n.setAttribute("direction", "rtl"); n.style.direction = "rtl";
    const a = n.getAttribute("text-anchor");
    if (a === "start" || !a) n.setAttribute("text-anchor", "end"); else if (a === "end") n.setAttribute("text-anchor", "start");
  }
  return n;
}
function measurer(svg) {
  const t = svgEl("text", { x: -9999, y: -9999, "aria-hidden": "true" }, svg);
  const cache = new Map();
  const m = (s, cls = "") => {
    const k = cls + "|" + s;
    if (!cache.has(k)) {
      t.setAttribute("class", cls); t.textContent = s;
      if (AR.test(s)) t.setAttribute("direction", "rtl"); else t.removeAttribute("direction");
      cache.set(k, t.getComputedTextLength());
    }
    return cache.get(k);
  };
  m.done = () => t.remove();
  return m;
}
function ellipsize(m, s, maxW, cls) {
  if (m(s, cls) <= maxW) return s;
  let lo = 1, hi = s.length;
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (m(s.slice(0, mid).trimEnd() + "…", cls) <= maxW) lo = mid; else hi = mid - 1; }
  return s.slice(0, lo).trimEnd() + "…";
}
function wrapText(m, s, maxW, cls, maxLines = 2) {
  s = String(s || "").replace(/\s+/g, " ").trim();
  if (m(s, cls) <= maxW) return [s];
  const lines = []; let cur = "";
  for (const w of s.split(" ")) { const t = cur ? cur + " " + w : w; if (!cur || m(t, cls) <= maxW) cur = t; else { lines.push(cur); cur = w; } }
  lines.push(cur);
  const out = lines.slice(0, maxLines);
  if (lines.length > maxLines) out[maxLines - 1] = lines.slice(maxLines - 1).join(" ");
  return out.map((l) => ellipsize(m, l, maxW, cls));
}
function hbarPath(x0, y, len, h, r = 4) {
  const s = Math.sign(len) || 1, L = Math.abs(len); r = Math.min(r, L, h / 2);
  const x1 = x0 + s * L;
  return `M${x0},${y}H${x1 - s * r}Q${x1},${y} ${x1},${y + r}V${y + h - r}Q${x1},${y + h} ${x1 - s * r},${y + h}H${x0}Z`;
}
function vbarPath(x, yBase, h, w, r = 4) {
  r = Math.min(r, h, w / 2); const yt = yBase - h;
  return `M${x},${yBase}V${yt + r}Q${x},${yt} ${x + r},${yt}H${x + w - r}Q${x + w},${yt} ${x + w},${yt + r}V${yBase}Z`;
}
function niceMax(v) { const p = Math.pow(10, Math.floor(Math.log10(v || 1))); const m = v / p; return [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].find((x) => m <= x + 1e-9) * p; }
function ticks(max, n = 4) { const step = niceMax(max / n); const out = []; for (let v = 0; v <= max + 1e-9; v += step) out.push(Math.round(v * 1000) / 1000); return out; }
function legendEl(parent, items, before) {
  const ul = h("ul", { class: "ds-legend" });
  for (const l of items) { const li = h("li", {}, ul); h("i", { class: "sw " + l.cls + (l.line ? " line" : ""), "aria-hidden": "true" }, li); h("span", {}, li, l.label); }
  if (before) parent.insertBefore(ul, before); else parent.appendChild(ul);
  return ul;
}
function sentence(S, title, items, max = 8) {
  const shown = items.slice(0, max).map(([l, v]) => `${l} ${v}`).join(", ");
  return `${title}: ${shown}.${items.length > max ? " " + S.every : ""}`;
}

function frame(el, f, S, { id, title, sub, legend }) {
  const fig = h("figure", { class: "ds-fig", id, "aria-labelledby": id + "-t" }, el);
  h("h3", { class: "ds-title", id: id + "-t" }, fig, f.T(title));
  if (sub) h("p", { class: "ds-sub" }, fig, f.T(sub));
  const host = h("div", { class: "ds-host" }, fig);
  if (legend && legend.length) legendEl(fig, legend, host);
  const tip = h("div", { class: "ds-tip", "aria-hidden": "true" }, fig);
  const live = h("p", { class: "sr", "aria-live": "polite" }, fig);
  let cur = null, ro = null;
  const hide = () => { tip.classList.remove("on"); if (cur) cur.classList.remove("cur"); cur = null; };
  const place = (lines, x, y) => {
    tip.replaceChildren(); lines.forEach((l, i) => h(i ? "span" : "b", {}, tip, l));
    tip.classList.add("on");
    const fw = fig.clientWidth, tw = tip.offsetWidth, th = tip.offsetHeight;
    let left = x + 12; if (left + tw > fw - 4) left = Math.max(4, x - tw - 12);
    let top = y - th - 10; if (top < 4) top = y + 18;
    tip.style.left = left + "px"; tip.style.top = top + "px";
  };
  fig.addEventListener("pointerdown", (e) => { if (!e.target.closest || !e.target.closest(".mark")) hide(); });
  const atPointer = (lines, ev) => { const r = fig.getBoundingClientRect(); place(lines, ev.clientX - r.left, ev.clientY - r.top); };
  const focusMark = (svg, i) => {
    const M = svg._marks; if (!M.length) return;
    i = Math.max(0, Math.min(M.length - 1, i)); svg._i = i;
    if (cur) cur.classList.remove("cur");
    cur = M[i].node; cur.classList.add("cur");
    const b = cur.getBoundingClientRect(), r = fig.getBoundingClientRect();
    place(M[i].lines, b.left - r.left + b.width / 2, b.top - r.top);
    live.textContent = M[i].lines.join(", ");
  };
  const F = {
    fig, host, f, S, rtl: f.lang === "ar",
    svg(parent, W, H, label) {
      const s = svgEl("svg", { class: "ds-svg", viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img", "aria-label": f.T(label + " " + S.keys), tabindex: 0, direction: "ltr" }, parent);
      s.style.direction = "ltr";
      s._marks = []; s._i = 0;
      s.addEventListener("focus", () => focusMark(s, s._i));
      s.addEventListener("blur", hide);
      s.addEventListener("keydown", (e) => {
        const k = e.key, n = s._marks.length; let i = s._i;
        if (k === "ArrowRight" || k === "ArrowDown") i++; else if (k === "ArrowLeft" || k === "ArrowUp") i--;
        else if (k === "Home") i = 0; else if (k === "End") i = n - 1; else if (k === "Escape") { hide(); return; } else return;
        e.preventDefault(); focusMark(s, i);
      });
      return s;
    },
    bind(svg, node, lines) {
      lines = lines.map((l) => f.T(String(l)));
      node.classList.add("mark"); svg._marks.push({ node, lines });
      node.addEventListener("pointermove", (ev) => atPointer(lines, ev));
      node.addEventListener("pointerdown", (ev) => atPointer(lines, ev));
      node.addEventListener("pointerleave", (ev) => { if (ev.pointerType === "mouse") hide(); });
    },
    table(cols, rows) {
      const d = h("details", { class: "ds-table" }, fig); h("summary", {}, d, S.table);
      const box = h("div", { class: "ds-table-box" }, d);
      const tb = h("table", {}, box); h("caption", { class: "sr" }, tb, fig.querySelector(".ds-title").textContent);
      const tr = h("tr", {}, h("thead", {}, tb));
      cols.forEach((c) => h("th", { scope: "col", class: c.n ? "n" : null }, tr, c.label));
      const body = h("tbody", {}, tb);
      rows.forEach((r) => {
        const row = h("tr", {}, body);
        r.forEach((v, i) => {
          const td = h("td", { class: cols[i].n ? "n" : null }, row);
          if (v && typeof v === "object") {
            const x = v.href ? h("a", { href: v.href }, td, v.text) : h("span", {}, td, v.text);
            if (v.lang) { x.setAttribute("lang", v.lang); x.setAttribute("dir", v.lang === "ar" ? "rtl" : "ltr"); }
          } else td.textContent = v ?? "";
        });
      });
      d.addEventListener("toggle", () => {
        if (d.open && box.scrollWidth > box.clientWidth + 1) { box.setAttribute("tabindex", "0"); box.setAttribute("role", "region"); box.setAttribute("aria-label", tb.caption.textContent); }
      });
    },
    note(s, cls = "ds-note") { if (s) h("p", { class: cls }, fig, f.T(s)); },
    draw(fn) {
      let w0 = 0;
      const run = (force) => { const w = Math.floor(host.clientWidth); if (!w || (w === w0 && !force)) return; w0 = w; hide(); fn(w); };
      run();
      ro = new ResizeObserver(() => run()); ro.observe(host);
      if (document.fonts && document.fonts.status !== "loaded") document.fonts.ready.then(() => run(true));
    },
    destroy() { if (ro) ro.disconnect(); fig.remove(); },
  };
  return F;
}

function bars(F, parent, rows, { W, label, labelW = 260, bar = 14, valFmt, maxLines = 2, wideMin = 400 }) {
  const f = F.f, rtl = F.rtl;
  const svg = F.svg(parent, W, 10, label);
  const m = measurer(svg);
  const total = (r) => (r.parts ? r.parts.reduce((a, p) => a + p.value, 0) : r.value);
  const vf = valFmt || ((r) => f.num(total(r)));
  const valW = Math.max(...rows.map((r) => m(vf(r), "val"))) + 10;
  const LH = 15, pad = 10;
  let LW = Math.min(labelW, Math.round(W * 0.4));
  const narrow = !(W >= wideMin && rows.every((r) => wrapText(m, r.label, LW, "lbl", 3).length <= 2));
  if (narrow) LW = W - 2;
  const x0 = narrow ? 1 : LW + pad;
  const plotW = Math.max(40, W - x0 - valW);
  const max = Math.max(...rows.map(total)) || 1;
  const X = (x) => (rtl ? W - x : x);
  let y = 2; const lay = [];
  for (const r of rows) {
    const lab = wrapText(m, r.label, LW, "lbl", maxLines);
    const sub = r.sub ? wrapText(m, r.sub, LW, "muted", 2) : [];
    const textH = (lab.length + sub.length) * LH;
    let rowH, by, ty;
    if (narrow) { ty = y + 12; by = y + textH + 3; rowH = textH + 3 + bar + 11; }
    else { rowH = Math.max(bar + 12, textH + 9); by = y + (rowH - bar) / 2; ty = y + (rowH - textH) / 2 + 11; }
    lay.push({ r, lab, sub, y, rowH, by, ty }); y += rowH;
  }
  const H = Math.ceil(y + 2);
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.setAttribute("height", H);
  m.done();
  const anchor = narrow ? (rtl ? "end" : "start") : (rtl ? "start" : "end"), ax = narrow ? X(1) : X(LW);
  for (const L of lay) {
    const { r } = L; let ty = L.ty;
    L.lab.forEach((s) => { txt(svg, ax, ty, s, { "text-anchor": anchor, class: "lbl" }); ty += LH; });
    L.sub.forEach((s) => { txt(svg, ax, ty, s, { "text-anchor": anchor, class: "muted" }); ty += LH; });
    const parts = r.parts || [{ cls: r.muted ? "dim" : r.cls || "s1", value: r.value }];
    const live = parts.filter((p) => p.value > 0);
    let acc = 0;
    live.forEach((p, j) => {
      const len = (p.value / max) * plotW, gap = j > 0 ? 2 : 0, L2 = Math.max(1.5, len - gap), xs = x0 + acc + gap;
      const d = j === live.length - 1 ? hbarPath(X(xs), L.by, (rtl ? -1 : 1) * L2, bar) : `M${X(xs)},${L.by}h${(rtl ? -1 : 1) * L2}v${bar}h${(rtl ? 1 : -1) * L2}Z`;
      svgEl("path", { d, class: p.cls }, svg);
      acc += Math.max(len, 1.5);
    });
    txt(svg, X(x0 + acc + 6), L.by + bar / 2 + 4, vf(r), { "text-anchor": rtl ? "end" : "start", class: "val" });
    const hit = svgEl("rect", { x: 0, y: L.y, width: W, height: L.rowH, class: "hit" }, svg);
    F.bind(svg, hit, r.tip);
  }
  if (!narrow) svgEl("line", { x1: X(x0), x2: X(x0), y1: 0, y2: H, class: "axis" }, svg);
  return svg;
}

function columns(F, parent, cats, series, { W, H = 260, log = false, label, topLabel, barW = 22, tipOf }) {
  const f = F.f;
  const svg = F.svg(parent, W, H, label);
  const m = measurer(svg);
  const totals = cats.map((_, i) => series.reduce((a, s) => a + (s.values[i] || 0), 0));
  const top = Math.max(...totals) || 1;
  const max = log ? Math.pow(10, Math.ceil(Math.log10(top))) : niceMax(top);
  const tk = log ? Array.from({ length: Math.round(Math.log10(max)) + 1 }, (_, i) => Math.pow(10, i)) : ticks(max);
  const ml = Math.ceil(Math.max(...tk.map((v) => m(f.num(v), "tick")))) + 10, mr = 4, mt = 20, mb = 22;
  const pw = W - ml - mr, ph = H - mt - mb;
  const LO = 0.5;
  const Y = (v) => (log ? mt + ph - (v <= 0 ? 0 : ((Math.log10(v) - Math.log10(LO)) / (Math.log10(max) - Math.log10(LO))) * ph) : mt + ph - (v / max) * ph);
  const band = pw / cats.length, bw = Math.max(4, Math.min(barW, band * 0.62));
  const labW = Math.max(...cats.map((c) => m(String(c), "tick")));
  const every = Math.max(1, Math.ceil((labW + 6) / band));
  const tls = cats.map((_, i) => (topLabel ? topLabel(i, totals[i], band) : ""));
  const tlEvery = Math.max(1, Math.ceil((Math.max(0, ...tls.map((s) => (s ? m(s, "val") : 0))) + 4) / band));
  m.done();
  const g = svgEl("g", { class: "tick" }, svg);
  tk.forEach((v) => { const y = Y(v); svgEl("line", { x1: ml, x2: W - mr, y1: y, y2: y, class: "grid" }, g); txt(g, ml - 7, y + 4, f.num(v), { "text-anchor": "end" }); });
  svgEl("line", { x1: ml, x2: W - mr, y1: mt + ph, y2: mt + ph, class: "axis" }, svg);
  cats.forEach((c, i) => {
    const x = ml + band * i + (band - bw) / 2; let base = 0;
    const present = series.map((s, j) => [s.values[i] || 0, j]).filter(([v]) => v > 0);
    const lastJ = present.length ? present[present.length - 1][1] : -1;
    series.forEach((s, j) => {
      const v = s.values[i] || 0; if (v <= 0) return;
      const y0 = Y(base), y1 = Y(base + v), gap = base > 0 ? 2 : 0, hh = Math.max(1, y0 - y1 - gap);
      const d = j === lastJ ? vbarPath(x, y0 - gap, hh, bw) : `M${x},${y0 - gap}v${-hh}h${bw}v${hh}Z`;
      svgEl("path", { d, class: s.cls }, svg);
      base += v;
    });
    if (i % every === 0) txt(svg, x + bw / 2, mt + ph + 16, String(c), { "text-anchor": "middle", class: "tick" });
    if (tls[i] && i % tlEvery === 0) txt(svg, x + bw / 2, Y(totals[i]) - 6, tls[i], { "text-anchor": "middle", class: "val" });
    const hit = svgEl("rect", { x: ml + band * i, y: mt - 6, width: band, height: ph + 6, class: "hit" }, svg);
    F.bind(svg, hit, tipOf(i, totals[i]));
  });
  return svg;
}

function lines(F, parent, title, cats, series, { W, H = 190 }) {
  const f = F.f;
  const svg = F.svg(parent, W, H, sentence(F.S, title, series.map((s) => [s.label, s.pts.map(([c, v]) => `${c} ${f.pc(v)}`).join(", ")]), 3));
  const m = measurer(svg);
  const ml = Math.ceil(m(f.pc(100), "tick")) + 10, mr = Math.ceil(m(f.pc(100), "val")) + 10, mt = 10, mb = 24;
  const pw = W - ml - mr, ph = H - mt - mb;
  const X = (i) => ml + (cats.length === 1 ? pw / 2 : (pw * i) / (cats.length - 1));
  const Y = (v) => mt + ph - (v / 100) * ph;
  const step = cats.length > 1 ? pw / (cats.length - 1) : pw;
  const every = Math.max(1, Math.ceil((Math.max(...cats.map((c) => m(String(c), "tick"))) + 8) / step));
  m.done();
  const g = svgEl("g", { class: "tick" }, svg);
  [0, 50, 100].forEach((v) => { svgEl("line", { x1: ml, x2: W - mr, y1: Y(v), y2: Y(v), class: v ? "grid" : "axis" }, g); txt(g, ml - 6, Y(v) + 4, f.pc(v), { "text-anchor": "end" }); });
  cats.forEach((c, i) => { if (i % every === 0) txt(svg, X(i), H - 6, String(c), { "text-anchor": "middle", class: "tick" }); });
  const ends = [];
  series.forEach((s) => {
    const pts = s.pts.map(([c, v]) => [X(cats.indexOf(c)), Y(v), c, v]);
    svgEl("path", { d: "M" + pts.map((p) => p[0].toFixed(1) + "," + p[1].toFixed(1)).join("L"), class: "line " + s.cls }, svg);
    pts.forEach((p) => { const c = svgEl("circle", { cx: p[0], cy: p[1], r: 4, class: "dot " + s.dot }, svg); F.bind(svg, c, [`${title}, ${p[2]}`, `${s.label}: ${f.p(p[3])}`]); });
    ends.push(pts[pts.length - 1]);
  });
  const clash = ends.some((a, i) => ends.some((b, j) => i < j && Math.abs(a[1] - b[1]) < 13));
  if (!clash) ends.forEach((e) => txt(svg, e[0] + 7, e[1] + 4, f.pc(Math.round(e[3])), { class: "val", "text-anchor": "start" }));
  return svg;
}

const panel = (parent, title) => { const p = h("div", { class: "ds-panel" }, parent); h("h4", {}, p, title); return p; };
const plot = (parent) => h("div", { class: "ds-plot" }, parent);

export function renderGraphOverview(el, st, { lang = "ar" } = {}) {
  const S = DS[lang], f = fmtr(lang, st), O = S.overview, ga = V(st, "graph.analysis"), et = V(st, "edges.total"), nodes = V(st, "nodes.total");
  const F = frame(el, f, S, { id: "ds-overview", title: O.title({ nodes, resolved: et.resolved }, f), sub: O.sub });
  const led = h("ul", { class: "ds-ledger" }); F.fig.insertBefore(led, F.host);
  [[nodes, O.tNodes], [et.total, O.tEdges], [et.resolved, O.tRes({ pct: et.pct_resolved }, f)], [ga.connected_nodes, O.tConn({ pct: ga.pct_connected }, f)], [ga.largest_component, O.tComp]]
    .forEach(([v, l]) => { const li = h("li", {}, led); h("b", {}, li, f.num(v)); h("span", {}, li, f.T(l)); });
  const panels = h("div", { class: "ds-panels" }, F.host);
  const p1 = panel(panels, O.pTypes), p2 = panel(panels, O.pEdges);
  legendEl(p2, [{ cls: "s1", label: S.resolved }, { cls: "dim", label: S.unresolved }]);
  const q1 = plot(p1), q2 = plot(p2);
  const types = V(st, "nodes.by_type"), kinds = V(st, "edges.by_kind");
  const tname = (t) => S.types[t] || t, kname = (k) => S.kinds[k] || k;
  const share = (a, b) => Math.round((1000 * a) / (b || 1)) / 10;
  F.draw(() => {
    q1.replaceChildren(); q2.replaceChildren();
    bars(F, q1, types.map((r) => ({ label: tname(r.type_class), value: r.n, tip: [tname(r.type_class), `${f.n(r.n)} (${f.p(r.pct)})`] })),
      { W: q1.clientWidth, labelW: 130, wideMin: 300, label: sentence(S, O.pTypes, types.map((r) => [tname(r.type_class), f.num(r.n)])) });
    bars(F, q2, kinds.map((k) => ({ label: kname(k.kind), parts: [{ cls: "s1", value: k.resolved }, { cls: "dim", value: k.unresolved }],
      tip: [kname(k.kind), `${S.resolved}: ${f.n(k.resolved)} (${f.p(share(k.resolved, k.total))})`, `${S.unresolved}: ${f.n(k.unresolved)}`, `${S.col.total}: ${f.n(k.total)}`] })),
      { W: q2.clientWidth, labelW: 170, wideMin: 300, label: sentence(S, O.pEdges, kinds.map((k) => [kname(k.kind), f.num(k.total)])) });
  });
  F.table([{ label: S.col.kind }, { label: S.resolved, n: 1 }, { label: S.unresolved, n: 1 }, { label: S.col.total, n: 1 }, { label: S.col.exact, n: 1 }],
    kinds.map((k) => [kname(k.kind), f.n(k.resolved), f.n(k.unresolved), f.n(k.total), f.p(share(k.resolved, k.total))]));
  F.note(O.src({ generated: st.generated }, f));
  return { destroy: F.destroy };
}

export function renderDegree(el, st, { lang = "ar" } = {}) {
  const S = DS[lang], f = fmtr(lang, st), D = S.degree, ga = V(st, "graph.analysis"), th = V(st, "hubs.cited_thresholds");
  const F = frame(el, f, S, { id: "ds-degree", title: D.title, sub: D.sub({ c100: th.c100 }, f) });
  const panels = h("div", { class: "ds-panels" }, F.host);
  const inb = ga.in_degree_log2_bins, outb = ga.out_degree_bins_all.filter((b) => b.degree !== "0" && b.nodes > 0);
  const binName = (b) => (b.from === b.to ? String(b.from) : `${b.from}–${b.to}`);
  const outName = (s) => String(s).replace("-", "–");
  const p1 = panel(panels, D.pIn), q1 = plot(p1);
  h("p", { class: "ds-axis" }, p1, f.T(typeof D.xIn === "function" ? D.xIn({}, f) : D.xIn));
  h("p", { class: "ds-axis" }, p1, f.T(D.zero({ n: ga.in_degree_bins_all[0].nodes }, f)));
  const p2 = panel(panels, D.pOut), q2 = plot(p2);
  h("p", { class: "ds-axis" }, p2, f.T(D.xOut));
  h("p", { class: "ds-axis" }, p2, f.T(D.zero({ n: ga.out_degree_bins_all[0].nodes }, f)));
  const tipIn = (i) => [`${S.col.linksIn}: ${f.iso(binName(inb[i]))}`, `${S.col.texts}: ${f.n(inb[i].nodes)}`];
  const tipOut = (i) => [`${S.col.linksOut}: ${f.iso(outName(outb[i].degree))}`, `${S.col.texts}: ${f.n(outb[i].nodes)}`];
  F.draw(() => {
    q1.replaceChildren(); q2.replaceChildren();
    const cats = inb.map((b) => String(b.from));
    columns(F, q1, cats, [{ cls: "s1", values: inb.map((b) => b.nodes) }], { W: q1.clientWidth, H: 230, log: true, barW: 20, tipOf: tipIn,
      topLabel: (i, v) => (i === 0 || i === cats.length - 1 ? f.num(v) : ""), label: sentence(S, D.pIn, inb.map((b) => [binName(b), f.num(b.nodes)]), 4) });
    columns(F, q2, outb.map((b) => outName(b.degree)), [{ cls: "s1", values: outb.map((b) => b.nodes) }], { W: q2.clientWidth, H: 230, log: true, barW: 20, tipOf: tipOut,
      topLabel: (i, v) => (i === 0 || i === outb.length - 1 ? f.num(v) : ""), label: sentence(S, D.pOut, outb.map((b) => [outName(b.degree), f.num(b.nodes)])) });
  });
  F.table([{ label: S.col.linksIn }, { label: S.col.texts, n: 1 }], inb.map((b) => [f.iso(binName(b)), f.n(b.nodes)]));
  F.note(D.src({ maxIn: ga.max_in_degree, maxOut: ga.max_out_degree }, f));
  return { destroy: F.destroy };
}

export function renderConnectedByDecade(el, st, { lang = "ar" } = {}) {
  const S = DS[lang], f = fmtr(lang, st), D = S.decade, ga = V(st, "graph.analysis"), rows = ga.connected_by_decade;
  const F = frame(el, f, S, { id: "ds-decade", title: D.title({ pct: ga.pct_connected }, f), sub: D.sub,
    legend: [{ cls: "s1", label: S.connected }, { cls: "dim", label: S.isolated }] });
  const q = plot(F.host);
  F.draw((W) => {
    q.replaceChildren();
    columns(F, q, rows.map((r) => f.dec(r.decade)), [{ cls: "s1", values: rows.map((r) => r.connected) }, { cls: "dim", values: rows.map((r) => r.isolated) }],
      { W, H: W < 520 ? 240 : 290, barW: 26, label: sentence(S, f.T(D.title({ pct: ga.pct_connected }, f)), rows.map((r) => [f.decL(r.decade), f.pc(r.pct)])),
        topLabel: (i, v, band) => f.pc(band < 46 ? Math.round(rows[i].pct) : rows[i].pct),
        tipOf: (i) => [f.decL(rows[i].decade), `${S.connected}: ${f.n(rows[i].connected)} (${f.p(rows[i].pct)})`, `${S.isolated}: ${f.n(rows[i].isolated)}`] });
  });
  F.table([{ label: S.col.decade }, { label: S.connected, n: 1 }, { label: S.isolated, n: 1 }, { label: S.col.share, n: 1 }],
    rows.map((r) => [f.decL(r.decade), f.n(r.connected), f.n(r.isolated), f.p(r.pct)]));
  F.note(D.src);
  return { destroy: F.destroy };
}

export function renderChanges(el, st, { lang = "ar" } = {}) {
  const S = DS[lang], f = fmtr(lang, st), C = S.changes, rows = V(st, "graph.analysis").changes_by_decade_kind;
  const K = [["amends", "s1"], ["completes", "s3"], ["repeals", "s2"], ["repeals_contrary", "s4"]];
  const F = frame(el, f, S, { id: "ds-changes", title: C.title, sub: C.sub, legend: K.map(([k, c]) => ({ cls: c, label: S.kinds[k] })) });
  const q = plot(F.host);
  const tot = (r) => K.reduce((a, [k]) => a + (r[k] || 0), 0);
  F.draw((W) => {
    q.replaceChildren();
    columns(F, q, rows.map((r) => f.dec(r.decade)), K.map(([k, c]) => ({ cls: c, values: rows.map((r) => r[k] || 0) })),
      { W, H: W < 520 ? 240 : 290, barW: 26, topLabel: (i, v) => f.num(v), label: sentence(S, C.title, rows.map((r) => [f.decL(r.decade), f.num(tot(r))])),
        tipOf: (i, v) => [f.decL(rows[i].decade)].concat(K.map(([k]) => `${S.kinds[k]}: ${f.n(rows[i][k] || 0)}`), [`${S.col.total}: ${f.n(v)}`]) });
  });
  F.table([{ label: S.col.decade }].concat(K.map(([k]) => ({ label: S.kinds[k], n: 1 })), [{ label: S.col.total, n: 1 }]),
    rows.map((r) => [f.decL(r.decade)].concat(K.map(([k]) => f.n(r[k] || 0)), [f.n(tot(r))])));
  F.note(C.src);
  return { destroy: F.destroy };
}

export function renderHubs(el, st, { lang = "ar", n = 12 } = {}) {
  const S = DS[lang], f = fmtr(lang, st), Hs = S.hubs, top = V(st, "hubs.top_cited").slice(0, n), prList = V(st, "hubs.top_pagerank");
  const prRank = new Map(prList.map((id, i) => [id, i + 1]));
  const F = frame(el, f, S, { id: "ds-hubs", title: Hs.title, sub: Hs.sub });
  const q = plot(F.host);
  const name = (r) => actName(r.type_class, r.number, r.number_year, lang);
  const rankOf = (r) => Hs.rank({ r: prRank.get(r.node_id), max: prList.length }, f);
  F.draw((W) => {
    q.replaceChildren();
    bars(F, q, top.map((r) => ({ label: name(r), sub: r.title, value: r.cited_by,
      tip: [r.date ? `${name(r)} ${S.of} ${f.date(r.date)}` : name(r), r.title, Hs.cited({ n: r.cited_by }, f), rankOf(r)].filter(Boolean) })),
      { W, labelW: 360, bar: 13, label: sentence(S, Hs.title, top.map((r) => [name(r), f.num(r.cited_by)]), 5) });
  });
  F.table([{ label: S.col.text }, { label: S.col.title }, { label: S.col.citedBy, n: 1 }, { label: S.col.rank, n: 1 }],
    top.map((r) => [{ text: name(r), href: actHref(r.node_id) }, { text: r.title, lang: textLang(r.title) }, f.n(r.cited_by), prRank.get(r.node_id) ? f.n(prRank.get(r.node_id)) : "—"]));
  F.note(Hs.src);
  return { destroy: F.destroy };
}

export function renderSectors(el, st, { lang = "ar" } = {}) {
  const S = DS[lang], f = fmtr(lang, st), Sx = S.sectors, rows = V(st, "class.sector_nodes"), iss = V(st, "measured.from_phase_reports").issuer_precision;
  const F = frame(el, f, S, { id: "ds-sectors", title: Sx.title, sub: Sx.sub });
  const q = plot(F.host);
  const nm = (s) => sectorName(s, lang);
  F.draw((W) => {
    q.replaceChildren();
    bars(F, q, rows.map((r) => ({ label: nm(r.sector), value: r.n, muted: r.sector === UNCLASSIFIED_SECTOR, tip: [nm(r.sector), `${f.n(r.n)} (${f.p(r.pct)})`] })),
      { W, labelW: 300, bar: 12, label: sentence(S, Sx.title, rows.map((r) => [nm(r.sector), f.num(r.n)]), 5) });
  });
  F.note(Sx.hand({ right: iss.right, of: iss.of }, f), "ds-hand");
  F.table([{ label: S.col.sector }, { label: S.col.texts, n: 1 }, { label: S.col.share, n: 1 }], rows.map((r) => [nm(r.sector), f.n(r.n), f.p(r.pct)]));
  F.note(Sx.src);
  return { destroy: F.destroy };
}

export function renderProposal(el, st, { lang = "ar" } = {}) {
  const S = DS[lang], f = fmtr(lang, st), P = S.proposal, v = V(st, "proposal.subject_rules_v2"), hc = V(st, "proposal.hand_check").test;
  const rows = v.per_subject_first_rule, rules = rows.filter((r) => r.subject !== NO_RULE).length;
  const F = frame(el, f, S, { id: "ds-proposal", title: P.title, sub: P.sub({ rules }, f) });
  const q = plot(F.host);
  const nm = (s) => (s === NO_RULE ? P.none : subjectName(s, lang));
  F.draw((W) => {
    q.replaceChildren();
    bars(F, q, rows.map((r) => ({ label: nm(r.subject), value: r.nodes, muted: r.subject === NO_RULE, tip: [nm(r.subject), `${f.n(r.nodes)} (${f.p(r.pct)})`] })),
      { W, labelW: 360, bar: 13, label: sentence(S, P.title, rows.map((r) => [nm(r.subject), f.num(r.nodes)]), 5) });
  });
  const [lo, hi] = hc.precision_ci95 || [];
  F.note(P.hand({ n: hc.n, ok: hc.labelled_right, lab: hc.labelled, none: hc.n - hc.labelled, ind: (hc.no_rule_but_individual || []).length, lo, hi }, f), "ds-hand");
  F.table([{ label: S.col.subject }, { label: S.col.texts, n: 1 }, { label: S.col.share, n: 1 }], rows.map((r) => [nm(r.subject), f.n(r.nodes), f.p(r.pct)]));
  F.note(P.src);
  return { destroy: F.destroy };
}

export function renderQuality(el, st, { lang = "ar" } = {}) {
  const S = DS[lang], f = fmtr(lang, st), Q = S.quality;
  const F = frame(el, f, S, { id: "ds-quality", title: Q.title, sub: Q.sub });
  const panels = h("div", { class: "ds-panels ds-three" }, F.host);
  const dg = V(st, "quality.digits_by_decade_edition"), nd = V(st, "quality.nodes_by_decade");
  const tf = V(st, "twins.coverage_by_decade"), ta = V(st, "twins.coverage_by_decade_ar");
  const decs = [...new Set(dg.map((r) => r.decade))].sort((a, b) => a - b), cats = decs.map(f.dec);
  const tdecs = [...new Set(ta.map((r) => r.decade).concat(tf.map((r) => r.decade)))].sort((a, b) => a - b), tcats = tdecs.map(f.dec);
  const P = [
    [Q.pDigits, cats, [{ label: Q.fr, cls: "ln1", dot: "s1", pts: dg.filter((r) => r.edition === "fr").map((r) => [f.dec(r.decade), r.pct]) },
      { label: Q.ar, cls: "ln2", dot: "s2", pts: dg.filter((r) => r.edition === "ar").map((r) => [f.dec(r.decade), r.pct]) }]],
    [Q.pActs, nd.map((r) => f.dec(r.decade)), [{ label: Q.dated, cls: "ln1", dot: "s1", pts: nd.map((r) => [f.dec(r.decade), r.pct_dated]) },
      { label: Q.arts, cls: "ln2", dot: "s2", pts: nd.map((r) => [f.dec(r.decade), r.pct_with_articles]) }]],
    [Q.pTwins, tcats, [{ label: Q.fr2ar, cls: "ln1", dot: "s1", pts: tf.map((r) => [f.dec(r.decade), r.pct]) },
      { label: Q.ar2fr, cls: "ln2", dot: "s2", pts: ta.map((r) => [f.dec(r.decade), r.pct]) }]],
  ].map(([title, c, series]) => {
    const p = panel(panels, title);
    legendEl(p, series.map((s) => ({ cls: s.dot, line: true, label: s.label })));
    return { title, c, series, q: plot(p) };
  });
  F.draw(() => { P.forEach((x) => { x.q.replaceChildren(); lines(F, x.q, x.title, x.c, x.series, { W: x.q.clientWidth }); }); });
  const at = (arr, d, k = "pct") => { const r = arr.find((x) => x.decade === d); return r ? f.p(r[k]) : ""; };
  const all = [...new Set(decs.concat(nd.map((r) => r.decade), tdecs))].sort((a, b) => a - b);
  F.table([{ label: S.col.decade }, { label: S.col.digitsFr, n: 1 }, { label: S.col.digitsAr, n: 1 }, { label: S.col.dated, n: 1 }, { label: S.col.arts, n: 1 }, { label: S.col.fr2ar, n: 1 }, { label: S.col.ar2fr, n: 1 }],
    all.map((d) => [f.decL(d), at(dg.filter((r) => r.edition === "fr"), d), at(dg.filter((r) => r.edition === "ar"), d), at(nd, d, "pct_dated"), at(nd, d, "pct_with_articles"), at(tf, d), at(ta, d)]));
  const arStart = st.coverage && st.coverage.ar && st.coverage.ar.per_year && st.coverage.ar.per_year[0] ? st.coverage.ar.per_year[0].year : ta[0] && ta[0].decade;
  F.note(Q.src({ arStart, arDec: Math.floor(+arStart / 10) * 10 }, f));
  return { destroy: F.destroy };
}

export function renderLawOrd(el, st, { lang = "ar" } = {}) {
  const S = DS[lang], f = fmtr(lang, st), L = S.lawOrd, rows = V(st, "nodes.ordinance_vs_law_by_decade"), e = V(st, "nodes.eighties_laws_ordinances");
  const D80 = 1980, r80 = rows.find((r) => r.decade === D80) || { lois: 0, ordonnances: 0 };
  const d = { law80n: e.lois_numbered_1980s, ord80: r80.ordonnances, ordCM: e.ordonnance_titles_naming_military_committee, law80: e.lois_in_1980s_issues };
  const F = frame(el, f, S, { id: "ds-laword", title: L.title(d, f), sub: L.sub(d, f), legend: [{ cls: "s1", label: S.types.loi }, { cls: "s2", label: S.types.ordonnance }] });
  const q = plot(F.host);
  F.draw((W) => {
    q.replaceChildren();
    const H = W < 520 ? 240 : 280;
    const svg = F.svg(q, W, H, sentence(S, f.T(L.title(d, f)), rows.map((r) => [f.decL(r.decade), `${S.types.loi} ${f.num(r.lois)}, ${S.types.ordonnance} ${f.num(r.ordonnances)}`]), 8));
    const m = measurer(svg);
    const max = niceMax(Math.max(...rows.flatMap((r) => [r.lois, r.ordonnances])) || 1), tk = ticks(max);
    const ml = Math.ceil(Math.max(...tk.map((v) => m(f.num(v), "tick")))) + 10, mr = 4, mt = 20, mb = 24;
    const pw = W - ml - mr, ph = H - mt - mb, band = pw / rows.length, bw = Math.max(4, Math.min(18, band * 0.34));
    const every = Math.max(1, Math.ceil((Math.max(...rows.map((r) => m(f.dec(r.decade), "tick"))) + 6) / band));
    m.done();
    const Y = (v) => mt + ph - (v / max) * ph;
    const g = svgEl("g", { class: "tick" }, svg);
    tk.forEach((v) => { svgEl("line", { x1: ml, x2: W - mr, y1: Y(v), y2: Y(v), class: "grid" }, g); txt(g, ml - 7, Y(v) + 4, f.num(v), { "text-anchor": "end" }); });
    svgEl("line", { x1: ml, x2: W - mr, y1: Y(0), y2: Y(0), class: "axis" }, svg);
    rows.forEach((r, i) => {
      const cx = ml + band * i + band / 2;
      [[r.lois, "s1", -bw - 1], [r.ordonnances, "s2", 1]].forEach(([v, c, dx]) => {
        if (v > 0) svgEl("path", { d: vbarPath(cx + dx, Y(0), Math.max(1, Y(0) - Y(v)), bw), class: c }, svg);
        else svgEl("rect", { x: cx + dx, y: Y(0) - 2, width: bw, height: 2, class: c }, svg);
        if (r.decade === D80) txt(svg, cx + dx + bw / 2, Y(v) - 6, f.num(v), { "text-anchor": "middle", class: "val" });
      });
      if (i % every === 0) txt(svg, cx, H - 8, f.dec(r.decade), { "text-anchor": "middle", class: "tick" });
      const hit = svgEl("rect", { x: ml + band * i, y: mt - 6, width: band, height: ph + 6, class: "hit" }, svg);
      F.bind(svg, hit, [f.decL(r.decade), `${S.types.loi}: ${f.n(r.lois)}`, `${S.types.ordonnance}: ${f.n(r.ordonnances)}`]);
    });
  });
  F.table([{ label: S.col.decade }, { label: S.types.loi, n: 1 }, { label: S.types.ordonnance, n: 1 }], rows.map((r) => [f.decL(r.decade), f.n(r.lois), f.n(r.ordonnances)]));
  F.note(L.src);
  return { destroy: F.destroy };
}

export const ALL = { overview: renderGraphOverview, degree: renderDegree, decade: renderConnectedByDecade, changes: renderChanges, hubs: renderHubs,
  sectors: renderSectors, proposal: renderProposal, quality: renderQuality, laword: renderLawOrd };
