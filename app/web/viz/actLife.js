import { el, fmtNum, fmtDate, strings, reducedMotion, tooltip, relCenter, rel, tableView, actName, parseActId } from "./lib.js";
import { actNo } from "../fmt.js";

const KIND_ORDER = ["repeals", "repeals_articles", "repeals_contrary", "amends", "completes"];
const GLYPH = {
  amends: { shape: "circle", fill: "var(--viz-amended)" },
  completes: { shape: "circle", hollow: true, fill: "var(--viz-amended)" },
  repeals: { shape: "diamond", fill: "var(--viz-repealed)" },
  repeals_articles: { shape: "diamond", half: true, fill: "var(--viz-repealed)" },
  repeals_contrary: { shape: "diamond", hollow: true, fill: "var(--viz-repealed)" },
};
const STATUS_COLOR = { presumed_in_force: "var(--viz-in-force)", amended: "var(--viz-amended)", partly_repealed_contrary_provisions: "var(--viz-amended)", repealed: "var(--viz-repealed)", unknown: "var(--viz-muted)" };
const yearOf = (iso) => { const [y, m = 7, d = 1] = String(iso).split("-").map(Number); return y + (m - 1) / 12 + (d - 1) / 365; };

export function groupLife(act) {
  const groups = new Map();
  for (const e0 of act.life || []) {
    if (e0.kind === "published" || e0.kind === "dated") continue;
    const e = e0.kind === "repeals" && (e0.articles || []).length ? { ...e0, kind: "repeals_articles" } : e0;
    const key = e.by.split(":").slice(1).join(":");
    let g = groups.get(key);
    if (!g) groups.set(key, (g = { key, date: e.date, dateSource: e.date_source, kinds: new Set(), editions: new Set(), titles: {}, ids: {}, arts: new Map() }));
    if (e.date && (!g.date || e.date < g.date)) { g.date = e.date; g.dateSource = e.date_source; }
    const ed = e.by.split(":")[0];
    g.kinds.add(e.kind); g.editions.add(ed); g.ids[ed] = e.by; if (e.by_title) g.titles[ed] = e.by_title;
    for (const a of e.articles || []) { if (!g.arts.has(a)) g.arts.set(a, new Set()); g.arts.get(a).add(e.kind); }
  }
  for (const g of groups.values()) g.repArts = [...g.arts.values()].filter((ks) => ks.has("repeals_articles")).length;
  const L = [...groups.values()].filter((g) => g.date).sort((a, b) => a.date.localeCompare(b.date));
  for (const g of L) { g.main = KIND_ORDER.find((k) => g.kinds.has(k)); const p = parseActId(g.ids.fr || g.ids.ar); g.type = p.type; g.number = p.number; g.year = p.year; }
  return L;
}

function glyph(parent, kind, r) {
  const G = GLYPH[kind];
  const attrs = G.hollow ? { fill: "var(--viz-surface)", style: `stroke:${G.fill};stroke-width:2.5px` } : { fill: G.fill };
  if (G.shape === "circle") return el("circle", { class: "m", r, ...attrs }, parent);
  const s = r * 1.15;
  if (G.half) {
    const g = el("g", { class: "m" }, parent);
    el("path", { d: `M0,${-s - 1} L${s + 1},0 L0,${s + 1} L${-s - 1},0 Z`, fill: "var(--viz-surface)", style: `stroke:${G.fill};stroke-width:2.5px` }, g);
    el("path", { d: `M${-s - 1},0 L${s + 1},0 L0,${s + 1} Z`, fill: G.fill }, g);
    return g;
  }
  return el("path", { class: "m", d: `M0,${-s - 1} L${s + 1},0 L0,${s + 1} L${-s - 1},0 Z`, ...attrs }, parent);
}

export function renderActLife(container, act, { lang = "ar", t, href = (id) => `#/act/${encodeURIComponent(id)}`, today = new Date().toISOString().slice(0, 10) } = {}) {
  const S = strings(lang, t), Lf = S.life;
  const name = actName(act.type, act.number, act.year, S);
  const groups = groupLife(act);
  const arts = (act.articles || []).map((a) => a.no).filter((n) => Number.isInteger(n));
  const artSet = new Set(arts);
  const touched = new Map(), other = new Map();
  for (const g of groups) for (const [a, ks] of g.arts) {
    const n = /^\d+$/.test(a) ? Number(a) : null;
    const tgt = n != null && artSet.has(n) ? touched : other, k = n != null && artSet.has(n) ? n : a;
    if (!tgt.has(k)) tgt.set(k, []);
    tgt.get(k).push({ g, ks });
  }

  container.replaceChildren();
  const fig = el("figure", { class: "viz viz-life" }, container);
  el("h3", { class: "viz-title" }, fig, Lf.title(name));
  if (act.title) { const tl = /[؀-ۿ]/.test(act.title) ? "ar" : "fr"; el("p", { class: "viz-def own-dir", lang: tl, dir: tl === "ar" ? "rtl" : "ltr" }, fig, act.title); }
  const st = act.status || "unknown";
  el("span", { class: "status-chip", style: `color:${STATUS_COLOR[st] || STATUS_COLOR.unknown}` }, fig, Lf.status[st] || st);
  const y0 = groups.length ? groups[0].date.slice(0, 4) : "", y1 = groups.length ? groups[groups.length - 1].date.slice(0, 4) : "";
  el("p", { class: "summary" }, fig, Lf.summary(act.date ? fmtDate(act.date, lang) : "", fmtNum(groups.length, lang), y0, y1, fmtNum(touched.size, lang), fmtNum(arts.length, lang)));
  const start = act.date || act.pub_date || (groups[0] && groups[0].date);
  if (!start) { el("p", { class: "viz-note" }, fig, Lf.noDate); return { destroy() {}, play() {}, groups }; }

  const lg = el("ul", { class: "viz-legend" }, fig);
  const kindsHere = new Set(groups.map((g) => g.main));
  { const li = el("li", {}, lg); el("i", { class: "dot", style: "background:var(--viz-ink)" }, li); li.append(act.date ? Lf.ev.dated : Lf.ev.published); }
  for (const k of KIND_ORDER.slice().reverse()) if (kindsHere.has(k)) {
    const G = GLYPH[k], li = el("li", { style: `color:${G.fill}` }, lg);
    el("i", { class: `${G.shape === "circle" ? "dot" : "diamond"} ${G.hollow ? "hollow" : ""} ${G.half ? "half" : ""}`, style: `background:${G.fill}` }, li);
    el("span", { style: "color:var(--viz-ink-2)" }, li, Lf.ev[k]);
  }

  const plot = el("div", { class: "viz-plot" }, fig);
  const tip = tooltip(fig);
  const W = Math.max(300, Math.round(plot.clientWidth || 640)), padX = W < 520 ? 22 : 34;
  const t0 = yearOf(start), t1 = Math.max(yearOf(today), groups.length ? yearOf(groups[groups.length - 1].date) : 0);
  const X = (iso) => padX + ((yearOf(iso) - t0) / (t1 - t0 || 1)) * (W - 2 * padX);
  const r = W < 520 ? 6 : 7, lanesEnd = [];
  for (const g of groups) {
    g.x = X(g.date);
    let lane = 0; while (lanesEnd[lane] != null && g.x - lanesEnd[lane] < 2 * r + 3) lane++;
    lanesEnd[lane] = g.x; g.lane = lane;
  }
  const nl = Math.max(1, lanesEnd.length), lineY = 34 + nl * (2 * r + 5), H = lineY + 40;
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, dir: "ltr", role: "group", "aria-label": `${Lf.title(name)}. ${Lf.def}` }, plot);
  const step = t1 - t0 > 40 ? 10 : 5;
  for (let y = Math.ceil(t0 / step) * step; y <= t1; y += step) {
    const x = X(`${y}-01-01`);
    el("line", { class: "grid", x1: x, x2: x, y1: 20, y2: lineY + 6 }, svg);
    el("text", { x, y: lineY + 22, "text-anchor": "middle" }, svg, String(y));
  }
  const x0 = X(start), xNow = X(today);
  const line = el("line", { class: "lifeline", x1: x0, x2: xNow, y1: lineY, y2: lineY }, svg);
  el("circle", { cx: x0, cy: lineY, r: r + 1, fill: "var(--viz-ink)", stroke: "var(--viz-surface)", "stroke-width": 2 }, svg);
  el("text", { x: x0, y: lineY + 36, "text-anchor": "start", class: "lbl" }, svg, act.date ? `${Lf.published} ${act.date.slice(0, 4)}` : `${Lf.ev.published} ${start.slice(0, 4)}`);
  const nowMark = el("g", {}, svg);
  el("line", { x1: xNow, x2: xNow, y1: lineY - 7, y2: lineY + 7, stroke: STATUS_COLOR[st] || "var(--viz-muted)", "stroke-width": 3, "stroke-linecap": "round" }, nowMark);
  el("text", { x: xNow, y: lineY + 36, "text-anchor": "end", class: "lbl" }, nowMark, Lf.today);
  const head = el("text", { class: "now-year halo", x: x0, y: 14, "text-anchor": "middle", opacity: 0 }, svg, "");

  const evs = groups.map((g, i) => {
    const cy = lineY - g.lane * (2 * r + 5);
    const n = g.arts.size, gname = actName(g.type, g.number, g.year, S);
    const kinds = KIND_ORDER.filter((k) => g.kinds.has(k)).map((k) => Lf.ev[k]).join(S.sep);
    const pos = el("g", { transform: `translate(${g.x.toFixed(1)} ${cy})` }, svg);
    const a = el("a", { class: "ev", href: href(g.ids.fr || g.ids.ar), tabindex: i ? -1 : 0,
      "aria-label": `${fmtDate(g.date, lang)}: ${kinds}, ${gname}. ${Lf.artsTouched(fmtNum(n, lang))}` }, pos);
    if (g.lane) el("line", { class: "stem", x1: 0, x2: 0, y1: r, y2: g.lane * (2 * r + 5) }, a);
    el("circle", { r: r + 6, fill: "transparent" }, a);
    glyph(a, g.main, r);
    el("circle", { class: "ring", r: r + 4 }, a);
    g.node = a; g.gname = gname; g.kindsText = kinds;
    return a;
  });
  const big = groups.reduce((b, g) => (g.arts.size > (b ? b.arts.size : 0) ? g : b), null);
  let bigLbl = null;
  if (big && big.arts.size > 1) {
    const cy = lineY - nl * (2 * r + 5) - 2;
    bigLbl = el("text", { x: big.x, y: cy, "text-anchor": big.x > W * 0.7 ? "end" : big.x < W * 0.3 ? "start" : "middle", class: "lbl halo" }, svg,
      `${actNo(big.number, big.year)} · ${Lf.artsTouched(fmtNum(big.arts.size, lang))}`);
  }

  let cells = new Map();
  let artWrap = null;
  if (arts.length) {
    el("h4", { class: "arts-h" }, fig, `${Lf.articles} (${fmtNum(arts.length, lang)})`);
    el("p", { class: "arts-def" }, fig, Lf.artDef);
    artWrap = el("div", { class: "arts", role: "img", "aria-label": `${Lf.articles}: ${Lf.summary(fmtDate(act.date, lang), fmtNum(groups.length, lang), y0, y1, fmtNum(touched.size, lang), fmtNum(arts.length, lang))}` }, fig);
    for (const n of arts) cells.set(n, el("i", { "data-a": n }, artWrap));
    const lg2 = el("ul", { class: "viz-legend arts-legend" }, fig);
    ["--viz-o1", "--viz-o2", "--viz-o3"].forEach((v, i) => { const li = el("li", {}, lg2); el("i", { style: `background:var(${v})` }, li); li.append(Lf.legendTimes[i]); });
    if (groups.some((g) => [...g.arts].some(([a, ks]) => (ks.has("repeals") || ks.has("repeals_articles")) && cells.has(Number(a))))) { const li = el("li", {}, lg2); el("i", { style: "background:var(--viz-repealed);background-image:linear-gradient(135deg,transparent 44%,var(--viz-surface) 44% 56%,transparent 56%)" }, li); li.append(Lf.repealedArt); }
    artWrap.addEventListener("pointermove", (e) => {
      const c = e.target.closest("i[data-a]"); if (!c) return tip.hide();
      const a = Number(c.dataset.a), L = (touched.get(a) || []).filter((x) => x.g.shown);
      const [px, py] = rel(fig, e);
      tip.show(px, py, Lf.art(fmtNum(a, lang)) + " · " + Lf.times(L.length),
        L.map(({ g, ks }) => ({ key: GLYPH[[...ks].sort((p, q) => KIND_ORDER.indexOf(p) - KIND_ORDER.indexOf(q))[0]].fill, shape: "dot", value: g.date.slice(0, 4), label: g.gname })));
    });
    artWrap.addEventListener("pointerleave", () => tip.hide());
  }
  if (other.size) el("p", { class: "arts-other" }, fig, `${Lf.other}${lang === "fr" ? " : " : ": "}${[...other.keys()].join(S.sep)}`);
  if (Lf.ltrNote) el("p", { class: "viz-note" }, fig, Lf.ltrNote);

  const tip2 = tip, hostRel = (node) => relCenter(fig, node);

  const applyArts = (g) => {
    for (const [a, ks] of g.arts) {
      const n = Number(a), c = cells.get(n); if (!c) continue;
      const cnt = (touched.get(n) || []).filter((x) => x.g.shown).length;
      c.dataset.n = Math.min(3, cnt);
      if (ks.has("repeals") || ks.has("repeals_articles")) c.classList.add("rep");
    }
  };
  const showEv = (g, anim) => { g.shown = true; if (anim) g.node.classList.add("pop"); g.node.style.opacity = 1; applyArts(g); };

  const focusEv = (g) => {
    evs.forEach((n) => n.classList.toggle("cur", n === g.node));
    if (artWrap) { artWrap.classList.add("dim"); for (const c of cells.values()) c.classList.remove("hl"); for (const a of g.arts.keys()) cells.get(Number(a))?.classList.add("hl"); }
    const [px, py] = hostRel(g.node.querySelector(".m"));
    const eds = g.editions.size > 1 ? Lf.both : Lf.only(S.ed2[[...g.editions][0]]);
    const title = g.titles[lang === "ar" ? "ar" : "fr"] || g.titles.fr || g.titles.ar || "";
    tip2.show(px, py, `${fmtDate(g.date, lang)}${g.dateSource === "issue" ? ` (${Lf.issueDate})` : ""}`, [
      { key: GLYPH[g.main].fill, shape: "dot", value: g.kindsText, label: g.gname },
      { value: Lf.artsTouched(fmtNum(g.arts.size, lang)), label: eds },
    ], title.slice(0, 140));
  };
  const unfocus = () => { evs.forEach((n) => n.classList.remove("cur")); if (artWrap) { artWrap.classList.remove("dim"); for (const c of cells.values()) c.classList.remove("hl"); } tip2.hide(); };
  groups.forEach((g, i) => {
    g.node.addEventListener("pointerenter", () => focusEv(g));
    g.node.addEventListener("pointerleave", () => { if (document.activeElement !== g.node) unfocus(); });
    g.node.addEventListener("focus", () => { evs.forEach((n, j) => n.setAttribute("tabindex", j === i ? 0 : -1)); focusEv(g); });
    g.node.addEventListener("blur", unfocus);
    g.node.addEventListener("keydown", (e) => {
      const d = { ArrowRight: 1, ArrowLeft: -1, Home: -1e6, End: 1e6 }[e.key];
      if (e.key === "Escape") return unfocus();
      if (d === undefined) return;
      e.preventDefault(); groups[Math.max(0, Math.min(groups.length - 1, i + d))].node.focus();
    });
  });

  tableView(fig, S.table, Lf.listHead, [
    ...(act.date ? [[fmtDate(act.date, lang), Lf.ev.dated, name, fmtNum(arts.length, lang)]] : []),
    ...(act.pub_date ? [[fmtDate(act.pub_date, lang), Lf.ev.published, name, "-"]] : []),
    ...groups.map((g) => [fmtDate(g.date, lang), g.kindsText, { text: g.gname, href: href(g.ids.fr || g.ids.ar) }, [...g.arts.keys()].join(S.sep) || "-"]),
  ]);

  let raf = 0;
  const finalState = () => { line.setAttribute("x2", xNow); head.setAttribute("opacity", 0); nowMark.style.opacity = 1; if (bigLbl) bigLbl.style.opacity = 1; groups.forEach((g) => { if (!g.shown) showEv(g, false); }); };
  const play = () => {
    cancelAnimationFrame(raf);
    groups.forEach((g) => { g.shown = false; g.node.classList.remove("pop"); g.node.style.opacity = 0; });
    for (const c of cells.values()) { delete c.dataset.n; c.classList.remove("rep"); }
    nowMark.style.opacity = 0; if (bigLbl) bigLbl.style.opacity = 0;
    const D = Math.max(1600, Math.min(4200, 1200 + groups.length * 160));
    let tStart;
    const f = (now) => {
      tStart ??= now;
      const p = Math.min(1, (now - tStart) / D), xh = x0 + (xNow - x0) * p;
      line.setAttribute("x2", xh.toFixed(1));
      head.setAttribute("x", Math.max(18, Math.min(W - 18, xh)).toFixed(1)); head.setAttribute("opacity", p < 1 ? 1 : 0);
      head.textContent = String(Math.floor(t0 + (t1 - t0) * p));
      for (const g of groups) if (!g.shown && g.x <= xh) showEv(g, true);
      if (p < 1) raf = requestAnimationFrame(f); else finalState();
    };
    raf = requestAnimationFrame(f);
  };
  if (reducedMotion()) finalState();
  else {
    groups.forEach((g) => (g.node.style.opacity = 0)); line.setAttribute("x2", x0); nowMark.style.opacity = 0; if (bigLbl) bigLbl.style.opacity = 0;
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { io.disconnect(); play(); } }, { threshold: 0.3 });
    io.observe(svg);
    const b = el("button", { type: "button", class: "viz-btn", style: "margin-block-start:.6rem" }, fig, S.replay);
    fig.insertBefore(b, fig.querySelector(".viz-table"));
    b.addEventListener("click", play);
  }
  return { destroy() { cancelAnimationFrame(raf); }, play, groups };
}
