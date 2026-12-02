import { el, fmtNum, fmtCompact, strings, onceInView, reducedMotion, tooltip, rel, tableView, niceTicks, figure, ease } from "./lib.js";

const SLOTS = ["var(--viz-s1)", "var(--viz-s2)", "var(--viz-s3)", "var(--viz-s4)"];

function stackedColumns(container, cfg) {
  const { rows, key, series, labels, xLabel, xTick, lang, S, title, def, note, markers = [], annotateMax = true, height } = cfg;
  const { fig, plot, cap } = figure(container, { title, def, note, cls: "viz-cols" });
  if (series.length > 1 && cfg.legend !== false) {
    const lg = el("ul", { class: "viz-legend" }, fig); fig.insertBefore(lg, plot);
    series.forEach((k, j) => { const li = el("li", {}, lg); el("i", { style: `background:${SLOTS[j]}` }, li); li.append(labels[k]); });
  }
  const live = el("div", { "aria-live": "polite", style: "position:absolute;inline-size:1px;block-size:1px;overflow:hidden;clip-path:inset(50%)" }, plot);
  const tip = tooltip(plot);

  let stopAnim = () => {};
  const draw = (animateIt) => {
    plot.querySelector("svg")?.remove();
    const W = Math.max(300, Math.round(plot.clientWidth || 640)), H = height || (W < 520 ? 210 : 260);
    const padL = 40, padR = 8, padT = 22, padB = 24, n = rows.length, pw = W - padL - padR, ph = H - padT - padB;
    const tot = rows.map((r) => series.reduce((s, k) => s + (r[k] || 0), 0));
    const { ticks, top } = niceTicks(Math.max(...tot), W < 520 ? 3 : 4);
    const band = pw / n, bw = Math.min(24, Math.max(2, band - Math.max(2, band * 0.22)));
    const X = (i) => padL + i * band + (band - bw) / 2, Y = (v) => padT + ph * (1 - v / top);
    const im0 = tot.indexOf(Math.max(...tot)), span = `${xLabel(rows[0][key])}–${xLabel(rows[n - 1][key])}`;
    const say = `${title}, ${span}. ${def} ${S.peak ? S.peak(xLabel(rows[im0][key]), fmtNum(tot[im0], lang)) : ""}`.trim();
    const svg = el("svg", cfg.still ? { viewBox: `0 0 ${W} ${H}`, width: W, height: H, dir: "ltr", role: "img", "aria-label": say }
      : { viewBox: `0 0 ${W} ${H}`, width: W, height: H, dir: "ltr", tabindex: 0, role: "group", "aria-label": say, "aria-roledescription": "chart" });
    plot.prepend(svg);
    for (const v of ticks) {
      el("line", { class: v ? "grid" : "base", x1: padL, x2: W - padR, y1: Y(v), y2: Y(v) }, svg);
      el("text", { x: padL - 6, y: Y(v) + 3.5, "text-anchor": "end" }, svg, fmtCompact(v, lang));
    }
    const cols = rows.map((r, i) => {
      const g = el("g", { class: "col" }, svg);
      let acc = 0;
      const present = series.filter((k) => r[k]);
      series.forEach((k, j) => {
        const v = r[k] || 0; if (!v) return;
        const isTop = k === present[present.length - 1];
        const y0 = Y(acc), y1 = Y(acc + v), gap = acc ? 2 : 0;
        const h = Math.max(0.5, y0 - y1 - gap), x = X(i);
        if (isTop) {
          const rr = Math.min(4, bw / 2, h);
          el("path", { d: `M${x},${y1 + h} V${y1 + rr} Q${x},${y1} ${x + rr},${y1} H${x + bw - rr} Q${x + bw},${y1} ${x + bw},${y1 + rr} V${y1 + h} Z`, fill: SLOTS[j] }, g);
        } else el("rect", { x, y: y1, width: bw, height: h, fill: SLOTS[j] }, g);
        acc += v;
      });
      return g;
    });
    rows.forEach((r, i) => {
      const lab = xTick(r[key], i, W);
      if (lab) el("text", { x: X(i) + bw / 2, y: H - 7, "text-anchor": "middle" }, svg, lab);
    });
    for (const m of markers) {
      const i = rows.findIndex((r) => r[key] === m.at); if (i < 0) continue;
      const x = X(i) - (band - bw) / 2 - 0.5;
      el("line", { x1: x, x2: x, y1: padT - 14, y2: padT + ph, stroke: "var(--viz-ink-2)", "stroke-width": 1, "shape-rendering": "crispEdges" }, svg);
      el("text", { x: x + 4, y: padT - 6, "text-anchor": "start", class: "lbl halo" }, svg, `${m.at} · ${m.label}`.replace(" · ", " "));
    }
    if (annotateMax && !(markers.length && W < 520)) {
      const im = tot.indexOf(Math.max(...tot));
      const anchor = im > n * 0.75 ? "end" : im < n * 0.25 ? "start" : "middle";
      el("text", { x: X(im) + (anchor === "end" ? bw : anchor === "start" ? 0 : bw / 2), y: Y(tot[im]) - 6, "text-anchor": anchor, class: "lbl-strong halo" }, svg,
        `${xLabel(rows[im][key])}: ${fmtNum(tot[im], lang)}`);
    }
    const cross = el("line", { class: "cross", y1: padT, y2: padT + ph }, svg);
    const hit = el("rect", { class: "hit", x: padL, y: padT, width: pw, height: ph + padB }, svg);
    let cur = -1;
    const show = (i, px, py) => {
      cur = i; const r = rows[i], cx = X(i) + bw / 2;
      cross.setAttribute("x1", cx); cross.setAttribute("x2", cx); cross.classList.add("on");
      cols.forEach((c, j) => c.setAttribute("opacity", j === i ? 1 : 0.55));
      const items = series.map((k, j) => ({ key: SLOTS[j], value: fmtNum(r[k] || 0, lang), label: labels[k] })).reverse();
      tip.show(px ?? cx * plot.clientWidth / W, py ?? Y(tot[i]) * plot.clientHeight / H, `${xLabel(r[key])} · ${fmtNum(tot[i], lang)}`, items);
      live.textContent = `${xLabel(r[key])}: ` + series.map((k) => `${labels[k]} ${fmtNum(r[k] || 0, lang)}`).join(", ");
    };
    const clear = () => { cur = -1; cross.classList.remove("on"); cols.forEach((c) => c.removeAttribute("opacity")); tip.hide(); };
    hit.addEventListener("pointermove", (e) => {
      const [px, py] = rel(plot, e), sx = px * W / plot.clientWidth;
      show(Math.max(0, Math.min(n - 1, Math.floor((sx - padL) / band))), px, py);
    });
    hit.addEventListener("pointerleave", clear);
    svg.addEventListener("blur", clear);
    svg.addEventListener("keydown", (e) => {
      const d = { ArrowRight: 1, ArrowLeft: -1, Home: -1e9, End: 1e9 }[e.key];
      if (d === undefined) { if (e.key === "Escape") clear(); return; }
      e.preventDefault();
      show(Math.max(0, Math.min(n - 1, (cur < 0 ? (d > 0 ? -1 : n) : cur) + d)));
    });

    stopAnim();
    if (!animateIt || reducedMotion()) return;
    const base = padT + ph;
    cols.forEach((g) => g.setAttribute("transform", `translate(0 ${base}) scale(1 0) translate(0 ${-base})`));
    stopAnim = onceInView(svg, () => {
      let t0, raf;
      const D = 1300, per = 520;
      const f = (now) => {
        t0 ??= now; const t = now - t0;
        cols.forEach((g, i) => {
          const s = ease(Math.max(0, Math.min(1, (t - (i / n) * (D - per)) / per)));
          g.setAttribute("transform", s >= 1 ? "" : `translate(0 ${base}) scale(1 ${s}) translate(0 ${-base})`);
        });
        if (t < D + 50) raf = requestAnimationFrame(f); else cols.forEach((g) => g.removeAttribute("transform"));
      };
      raf = requestAnimationFrame(f);
      stopAnim = () => cancelAnimationFrame(raf);
    });
  };
  draw(!cfg.still);
  let lastW = plot.clientWidth;
  const ro = new ResizeObserver(() => { if (Math.abs(plot.clientWidth - lastW) > 24) { lastW = plot.clientWidth; draw(false); } });
  ro.observe(plot);

  tableView(fig, S.table, [cfg.keyHead, ...series.map((k) => labels[k]), ...(series.length > 1 ? [S.total] : [])],
    rows.map((r) => [xLabel(r[key]), ...series.map((k) => fmtNum(r[k] || 0, lang)), ...(series.length > 1 ? [fmtNum(tot0(r, series), lang)] : [])]));
  fig.appendChild(cap);
  return { destroy() { ro.disconnect(); stopAnim(); } };
}
const tot0 = (r, series) => series.reduce((s, k) => s + (r[k] || 0), 0);

export function renderColumns(container, rows, opts) {
  const S = strings(opts.lang || "ar", opts.t);
  return stackedColumns(container, { ...opts, rows, S, lang: opts.lang || "ar" });
}

export function renderPagesByYear(container, data, { lang = "ar", t, still = false, arStart } = {}) {
  const S = strings(lang, t), P = S.pages;
  arStart = arStart ?? (data.find((r) => r.ar > 0) || {}).year;
  return stackedColumns(container, {
    rows: data, key: "year", series: ["fr", "ar"], labels: S.edition, lang, S, keyHead: S.year,
    title: P.title, def: P.def, note: P.note, markers: [{ at: arStart, label: P.arStart }], still,
    xLabel: (y) => String(y), xTick: (y, i, W) => (y % (W < 520 ? 20 : 10) === 0 ? String(y) : ""),
  });
}

const decadeLabel = (d, lang) => (lang === "en" ? `${d}s` : String(d));

export function renderTextsByDecade(container, data, { lang = "ar", t, still = false } = {}) {
  const S = strings(lang, t), X = S.texts;
  return stackedColumns(container, {
    rows: data, key: "decade", series: ["laws", "decrees", "orders", "decisions"], labels: X.series, lang, S, keyHead: S.decade,
    title: X.title, def: X.def, note: X.note, xLabel: (d) => decadeLabel(d, lang), xTick: (d) => decadeLabel(d, lang), still,
  });
}

export function renderChangesByDecade(container, data, { lang = "ar", t, still = false } = {}) {
  const S = strings(lang, t), X = S.changes;
  return stackedColumns(container, {
    rows: data, key: "decade", series: ["amends", "completes", "repeals", "repeals_contrary"], labels: X.series, lang, S, keyHead: S.decade,
    title: X.title, def: X.def, note: S.texts.note, xLabel: (d) => decadeLabel(d, lang), xTick: (d) => decadeLabel(d, lang), still,
  });
}
