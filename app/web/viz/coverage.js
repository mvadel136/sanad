import { el, fmtNum, strings, reducedMotion, tooltip, rel, relCenter, tableView, figure, onceInView } from "./lib.js";

export function numbersByYear(c) {
  const byYear = new Map();
  if (c.runs) for (const [y, a, b] of c.runs) for (let n = a; n <= b; n++) push(byYear, y, { n, held: true });
  else {
    const miss = new Set(c.missing.map((m) => m.number)), held = [];
    for (let n = c.first; n <= c.last; n++) if (!miss.has(n)) held.push(n);
    let i = 0;
    for (const { year, issues } of c.per_year) for (let k = 0; k < issues && i < held.length; k++) push(byYear, year, { n: held[i++], held: true });
  }
  for (const m of c.missing) push(byYear, m.year_between[0], { n: m.number, held: false, between: m.year_between });
  for (const L of byYear.values()) L.sort((a, b) => a.n - b.n);
  return byYear;
}
const push = (m, k, v) => { if (!m.has(k)) m.set(k, []); m.get(k).push(v); };

export function renderCoverage(container, data, { lang = "ar", t, from, to } = {}) {
  const yrs = ["fr", "ar"].flatMap((e) => (data[e] ? data[e].per_year.map((r) => r.year) : []));
  from = from ?? Math.min(...yrs); to = to ?? Math.max(...yrs);
  const S = strings(lang, t), C = S.cov, eds = ["fr", "ar"].filter((e) => data[e]);
  const { fig, plot, cap } = figure(container, { title: C.title, def: C.def, note: C.note, cls: "viz-cov" });
  const sums = el("ul", { class: "sums" }, fig); fig.insertBefore(sums, plot);
  for (const e of eds) {
    const c = data[e], li = el("li", {}, sums);
    el("b", {}, li, S.edition[e]); li.append(C.sum("", fmtNum(c.held, lang), fmtNum(c.expected, lang), String(c.first), String(c.last)).replace(/^\s*:\s*/, lang === "fr" ? " : " : ": "));
  }
  const lg = el("ul", { class: "viz-legend" }, fig); fig.insertBefore(lg, plot);
  { const li = el("li", {}, lg); el("i", { style: "background:var(--viz-held)" }, li); li.append(C.held); }
  { const li = el("li", {}, lg); el("i", { style: "background:var(--viz-missing);box-shadow:0 0 0 2px var(--viz-surface),0 0 0 3.5px var(--viz-missing)" }, li); li.append(C.missing); }
  const tip = tooltip(plot);

  const years = []; for (let y = from; y <= to; y++) years.push(y);
  const by = Object.fromEntries(eds.map((e) => [e, numbersByYear(data[e])]));
  const maxN = Math.max(...eds.flatMap((e) => [...by[e].values()].map((L) => L.length)));
  const W = Math.max(300, Math.round(plot.clientWidth || 640)), wide = W >= 720;
  let p, H, place, labelsAt;
  let pw = 0;
  if (wide) {
    const padL = 64, padT = 22, gapP = 44, axisH = 18;
    pw = (W - padL - 8) / years.length; p = Math.min(pw, 9);
    const panelH = maxN * p;
    H = padT + eds.length * (panelH + axisH) + (eds.length - 1) * gapP + 4;
    const base = (ei) => padT + ei * (panelH + axisH + gapP) + panelH;
    place = (ei, yi, k) => [padL + yi * pw + (pw - p) / 2, base(ei) - (k + 1) * p];
    labelsAt = (svg) => {
      eds.forEach((e, ei) => {
        el("text", { x: padL - 8, y: base(ei) - 2, "text-anchor": "end", class: "lbl" }, svg, S.ed2[e]);
        el("line", { x1: padL, x2: W - 8, y1: base(ei) + 1.5, y2: base(ei) + 1.5, stroke: "var(--viz-ink-2)", "stroke-width": 1, "shape-rendering": "crispEdges" }, svg);
        years.forEach((y, yi) => { if (y % 10 === 0) el("text", { x: padL + yi * pw + pw / 2, y: base(ei) + 15, "text-anchor": "middle" }, svg, String(y)); });
      });
    };
  } else {
    const padL = 36, padT = 22, gapB = 14;
    p = Math.max(4, (W - padL - gapB * (eds.length - 1) - 4) / (eds.length * maxN));
    H = padT + years.length * p + 6;
    place = (ei, yi, k) => [padL + ei * (maxN * p + gapB) + k * p, padT + yi * p];
    labelsAt = (svg) => {
      eds.forEach((e, ei) => el("text", { x: padL + ei * (maxN * p + gapB), y: 12, "text-anchor": "start", class: "lbl" }, svg, S.ed2[e]));
      years.forEach((y, yi) => { if (y % 5 === 0) el("text", { x: padL - 6, y: padT + yi * p + p - 0.5, "text-anchor": "end", style: "font-size:10px" }, svg, String(y)); });
    };
  }
  const cs = Math.max(2, p - (p >= 7 ? 2 : 1));
  const csw = wide ? Math.max(2, pw - (pw >= 7 ? 2 : 1)) : cs;
  const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, dir: "ltr", role: "group", "aria-label": `${C.title}. ${C.def}` });
  plot.prepend(svg);
  const anim = !reducedMotion();
  if (anim) fig.classList.add("anim");
  labelsAt(svg);
  const gC = el("g", {}, svg), gM = el("g", {}, svg), index = new Map();
  const missRuns = [];
  eds.forEach((e, ei) => years.forEach((y, yi) => {
    const L = by[e].get(y) || [];
    L.forEach((it, k) => {
      const [x, yy] = place(ei, yi, k);
      el("rect", { class: `cell ${it.held ? "held" : "miss"}`, x: (wide ? x - (pw - p) / 2 + (pw - csw) / 2 : x).toFixed(2), y: yy.toFixed(2), width: csw.toFixed(2), height: cs.toFixed(2), rx: cs > 6 ? 1.5 : 0.5,
        style: anim ? `--d:${((yi / years.length) * 1.1).toFixed(3)}s` : null }, gC);
      index.set(`${ei}:${yi}:${k}`, { e, y, ...it });
      if (!it.held) {
        const r = missRuns[missRuns.length - 1];
        if (r && r.e === e && r.yi === yi && r.k1 === k - 1) { r.k1 = k; r.n1 = it.n; }
        else missRuns.push({ e, ei, yi, y, k0: k, k1: k, n0: it.n, n1: it.n, between: it.between });
      }
    });
  }));
  const listParts = {};
  missRuns.forEach((r, i) => {
    const [xa0, ya0] = place(r.ei, r.yi, r.k0), [xb0, yb0] = place(r.ei, r.yi, r.k1);
    const xa = Math.min(xa0, xb0), xb = Math.max(xa0, xb0), ya = Math.min(ya0, yb0), yb = Math.max(ya0, yb0);
    const pad = Math.max(2.5, p * 0.45);
    const num = r.n0 === r.n1 ? String(r.n0) : `\u2066${r.n0}–${r.n1}\u2069`;
    const label = `${S.edition[r.e]}${S.sep}${C.issue(num)}: ${C.missing}${S.sep}${C.between(r.between)}`;
    const g = el("g", { class: "missmark", role: "img", "aria-label": label, style: anim ? `--d:${(1.25 + i * 0.08).toFixed(2)}s` : null }, gM);
    el("rect", { class: "missring beat", x: xa - pad, y: ya - pad, width: xb - xa + cs + 2 * pad, height: yb - ya + cs + 2 * pad, rx: 3, style: anim ? `--d:${(1.4 + i * 0.08).toFixed(2)}s` : null }, g);
    if (wide) el("text", { x: xa + cs / 2, y: ya - pad - 5, "text-anchor": r.yi > years.length * 0.8 ? "end" : "middle", class: "lbl-strong halo" }, g, `${C.issue(num)}`);
    g.addEventListener("focus", () => { const [px, py] = relCenter(plot, g.querySelector("rect")); tip.show(px, py, `${S.edition[r.e]} · ${C.issue(num)}`, [{ key: "var(--viz-missing)", value: C.missing, label: C.between(r.between) }]); });
    g.addEventListener("blur", () => tip.hide());
    (listParts[r.e] ||= []).push(`${C.issue(num)} (${C.between(r.between)})`);
  });
  if (anim) onceInView(fig, () => requestAnimationFrame(() => fig.classList.add("go")), 0);

  svg.addEventListener("pointermove", (ev) => {
    const r = svg.getBoundingClientRect(), sx = (ev.clientX - r.left) * W / r.width, sy = (ev.clientY - r.top) * H / r.height;
    let hit = null;
    for (let ei = 0; ei < eds.length && !hit; ei++) {
      const [x0, y0] = place(ei, 0, 0);
      const yi = wide ? Math.floor((sx - (x0 - (pw - p) / 2)) / pw) : Math.floor((sy - y0) / p);
      const k = wide ? Math.floor((y0 + p - sy) / p) : Math.floor((sx - x0) / p);
      hit = index.get(`${ei}:${yi}:${k}`);
    }
    if (!hit) return tip.hide();
    const [px, py] = rel(plot, ev);
    tip.show(px, py, `${S.edition[hit.e]} · ${C.issue(String(hit.n))}`,
      [{ key: hit.held ? "var(--viz-held)" : "var(--viz-missing)", value: hit.held ? C.held : C.missing, label: hit.held ? String(hit.y) : C.between(hit.between) }]);
  });
  svg.addEventListener("pointerleave", () => tip.hide());

  const ml = el("p", { class: "miss-list" }, fig);
  el("b", {}, ml, `${C.missingList}: `);
  const sep = lang === "ar" ? "، " : ", ", sep2 = lang === "ar" ? "؛ " : lang === "fr" ? " ; " : "; ", colon = lang === "fr" ? " : " : ": ";
  ml.append(eds.map((e) => `${S.edition[e]}${colon}${(listParts[e] || [C.none]).join(sep)}`).join(sep2));
  tableView(fig, S.table, C.tableHead, years.filter((y) => eds.some((e) => by[e].get(y))).map((y) => [String(y), ...["fr", "ar"].map((e) => {
    const L = by[e]?.get(y) || []; const h = L.filter((x) => x.held).length, m = L.length - h;
    return L.length ? `${fmtNum(h, lang)}${m ? ` (+${fmtNum(m, lang)} ${C.missing})` : ""}` : "-";
  })]));
  fig.appendChild(cap);
  return { destroy() {} };
}
