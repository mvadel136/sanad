import { fmtNum, actName, typeName, ltr } from "../fmt.js";

const URL_DATA = new URL("../data/network-full.json", import.meta.url).href;
const URL_TITLES = new URL("../data/network-titles.json", import.meta.url).href;
const TAU = Math.PI * 2;
const TOP_N = 30;
const FALLBACK = { cls: ["#1F5FAD", "#B57C0C", "#1F9384", "#8E5BC4", "#66728A"], edge: ["#14213D", "#B0261C", "#B9C6D6"], surface: "#FBFCFD", ink: "#14213D", ink2: "#3B4763" };
const EDGE_ALPHA = [0.45, 0.6, 0.8];
const EDGE_ORDER = [2, 0, 1];
const ISO_MIX = 0.42;
const DIM = 0.14;

let DATA = null, DATA_P = null, TITLES = null, TITLES_P = null;

function norm(s) {
  return String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
    .replace(/[ً-ٰٟۖ-ۭ]/g, "").replace(/ـ/g, "")
    .replace(/[أإآٱ]/g, "ا").replace(/ة/g, "ه").replace(/ى/g, "ي").replace(/ؤ/g, "و").replace(/ئ/g, "ي")
    .replace(/œ/g, "oe").replace(/æ/g, "ae").replace(/[’'`]/g, " ");
}
const TYPE_WORDS = {
  loi: ["loi", "lois", "law", "laws", "قانون", "القانون", "قوانين"],
  ordonnance: ["ordonnance", "ordonnances", "ordinance", "ordinances", "امر", "الامر", "اوامر"],
  "décret": ["decret", "decrets", "decree", "decrees", "مرسوم", "المرسوم", "مراسيم"],
  "arrêté": ["arrete", "arretes", "order", "orders", "مقرر", "المقرر", "مقررات"],
  "décision": ["decision", "decisions", "قرار", "القرار", "قرارات"],
};
const STOP = new Set(["n", "no", "num", "numero", "number", "رقم", "de", "du", "des", "la", "le", "les", "l", "d", "et", "of", "the", "a", "an", "en", "in", "و"]);

function parseColor(c, fb) {
  const s = String(c || "").trim();
  let m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(s);
  if (m) { let h = m[1]; if (h.length === 3) h = h.replace(/./g, "$&$&"); return [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16)); }
  m = /^rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)/i.exec(s);
  if (m) return [+m[1], +m[2], +m[3]];
  return fb ? parseColor(fb) : [0, 0, 0];
}
const hex = (rgb) => "#" + rgb.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
const mix = (a, b, t) => a.map((v, i) => v * t + b[i] * (1 - t));

async function loadData() {
  if (DATA) return DATA;
  DATA_P ??= (async () => {
    const r = await fetch(URL_DATA);
    if (!r.ok) throw new Error(`${r.status} ${URL_DATA}`);
    const j = await r.json();
    const n = j.n, y0 = j.ring.y0, nYears = j.ring.y1 - y0 + 1;
    const X = Float32Array.from(j.x), Y = Float32Array.from(j.y);
    const type = new Uint8Array(n), cls = new Uint8Array(n), ed = new Uint8Array(n), yIdx = new Uint8Array(n), year = new Int16Array(n);
    for (let i = 0; i < n; i++) { type[i] = j.t.charCodeAt(i) - 48; cls[i] = j.typeClass[type[i]]; ed[i] = j.ed.charCodeAt(i) - 48; }
    let p = 0;
    for (const [y, c] of j.years) for (let k = 0; k < c; k++, p++) { year[p] = y || 0; yIdx[p] = y ? y - y0 : nYears; }
    const rawYear = new Map(j.yx || []);
    const m = j.ea.length, EA = Int32Array.from(j.ea), EB = Int32Array.from(j.eb), EC = new Uint8Array(m), deg = new Uint16Array(n);
    for (let e = 0; e < m; e++) { EC[e] = j.kindClass[j.ek.charCodeAt(e) - 48]; deg[EA[e]]++; deg[EB[e]]++; }
    const start = new Int32Array(n + 1);
    for (let i = 0; i < n; i++) start[i + 1] = start[i] + deg[i];
    const fillAt = start.slice(0, n), adjN = new Int32Array(2 * m), adjE = new Int32Array(2 * m);
    for (let e = 0; e < m; e++) { const a = EA[e], b = EB[e]; adjN[fillAt[a]] = b; adjE[fillAt[a]++] = e; adjN[fillAt[b]] = a; adjE[fillAt[b]++] = e; }
    const sq = new Float32Array(n);
    for (let i = 0; i < n; i++) sq[i] = Math.sqrt(deg[i]);
    const groups = [];
    for (let c = 0; c < j.classes.length; c++) {
      const iso = [], lk = [];
      for (let i = 0; i < n; i++) if (cls[i] === c) (deg[i] ? lk : iso).push(i);
      lk.sort((a, b) => deg[b] - deg[a] || a - b);
      groups.push({ iso: Int32Array.from(iso), lk: Int32Array.from(lk) });
    }
    const byEC = [0, 1, 2].map((c) => { const L = []; for (let e = 0; e < m; e++) if (EC[e] === c) L.push(e); return Int32Array.from(L); });
    const W = j.world, G = 200, cs = W / G, cell = new Int32Array(n), cStart = new Int32Array(G * G + 1);
    for (let i = 0; i < n; i++) { cell[i] = Math.min(G - 1, (Y[i] / cs) | 0) * G + Math.min(G - 1, (X[i] / cs) | 0); cStart[cell[i] + 1]++; }
    for (let c = 0; c < G * G; c++) cStart[c + 1] += cStart[c];
    const cPos = cStart.slice(0, G * G), cItems = new Int32Array(n);
    for (let i = 0; i < n; i++) cItems[cPos[cell[i]]++] = i;
    const yearOf = (i) => rawYear.get(i) ?? (year[i] || null);
    const canon = new Int32Array(n), rawNo = new Int32Array(n);
    for (let i = 0; i < n; i++) {
      let s = String(j.no[i]); const y = yearOf(i);
      rawNo[i] = /^\d+$/.test(s) ? +s : -1;
      if (y && /^\d+$/.test(s)) { const ys = String(y); if (y < 2000 && s.length > 3 && s.startsWith(ys.slice(2))) s = s.slice(2); if (y >= 2000 && s.length > 4 && s.startsWith(ys)) s = s.slice(4); }
      const d = s.replace(/\D/g, "");
      canon[i] = d ? +d : -1;
    }
    let maxSq = 0;
    for (let i = 0; i < n; i++) if (sq[i] > maxSq) maxSq = sq[i];
    DATA = { j, n, m, X, Y, type, cls, ed, yIdx, year, yearOf, EA, EB, EC, deg, sq, start, adjN, adjE, groups, byEC, G, cs, cStart, cItems, canon, rawNo, nYears, maxSq };
    return DATA;
  })();
  try { return await DATA_P; } catch (e) { DATA_P = null; throw e; }
}

function loadTitles(D) {
  if (TITLES) return Promise.resolve(TITLES);
  TITLES_P ??= fetch(URL_TITLES).then((r) => { if (!r.ok) throw new Error(`${r.status} ${URL_TITLES}`); return r.json(); }).then((t) => {
    if (t.key !== D.j.key || t.titles.length !== D.n) throw new Error("titles built for another node order");
    TITLES = { list: t.titles, normed: t.titles.map(norm) };
    return TITLES;
  }).catch((e) => { TITLES_P = null; throw e; });
  return TITLES_P;
}

function h(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null && v !== false) e.setAttribute(k, v === true ? "" : v);
  for (const k of kids.flat()) if (k != null && k !== false) e.append(k);
  return e;
}

export async function mountNetworkFull(el, { lang = "ar", dir, href = (id) => `#/act/${encodeURIComponent(id)}`, t } = {}) {
  dir ||= lang === "ar" ? "rtl" : "ltr";
  if (!t) t = (await import("./netFullStrings.js")).NETFULL[lang];
  const N = (v) => (v == null ? "" : lang === "ar" ? ltr(fmtNum(v, "ar")) : fmtNum(v, lang));
  const Y_ = (v) => (lang === "ar" ? ltr(String(v)) : String(v));
  let D;
  try { D = await loadData(); } catch (e) {
    console.warn("netFull:", e);
    el.replaceChildren(h("p", { class: "nf-fail", role: "alert" }, t.loadFailed || ""));
    return null;
  }
  const { j, n, X, Y, type, cls, ed, yIdx, yearOf, EA, EB, EC, deg, sq, start, adjN, adjE, groups, byEC, G, cs, cStart, cItems } = D;
  const C0 = j.counts, ring = j.ring, CL = j.classes, nCl = CL.length;
  const SFX = new Map(j.sfx || []);
  const idOf = (i) => { const y = yearOf(i); return `${ed[i] ? "ar" : "fr"}:${j.types[type[i]]}:${j.no[i]}-${y == null ? "None" : y}${SFX.get(i) || ""}`; };
  const nameOf = (i) => actName(j.types[type[i]], j.no[i], yearOf(i), lang);
  const yearTxt = (i) => { const y = D.year[i]; return y ? t.year(Y_(y)) : t.noYear; };
  const chg = C0.byEdgeClass;
  const summary = t.summary(N(C0.texts), N(C0.linked), N(C0.isolated), N(C0.links), N(chg.reference), N(chg.change), N(chg.repeal));

  const uid = "nf" + Math.random().toString(36).slice(2, 8);
  el.replaceChildren();
  const root = h("figure", { class: "viz nf", dir, lang, "aria-labelledby": uid + "-h" });
  el.append(root);
  const title = h("h3", { class: "viz-title", id: uid + "-h" }, t.title);
  const def = h("p", { class: "viz-def" }, t.def);
  const input = h("input", { type: "search", id: uid + "-q", class: "nf-q", autocomplete: "off", spellcheck: "false", dir: "auto", placeholder: t.searchPh, "aria-describedby": uid + "-ex " + uid + "-st", enterkeyhint: "search" });
  const btnClear = h("button", { type: "button", class: "nf-clear", hidden: true, "aria-label": t.clear, title: t.clear });
  btnClear.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg>';
  const status = h("p", { class: "nf-status", id: uid + "-st", role: "status", "aria-live": "polite" });
  const listHead = h("p", { class: "nf-listhead", hidden: true }, t.firstMatches);
  const list = h("ul", { class: "nf-list" });
  const form = h("form", { class: "nf-search", role: "search" },
    h("label", { for: uid + "-q", class: "nf-label" }, t.search),
    h("div", { class: "nf-qrow" }, input, btnClear),
    h("p", { class: "nf-ex", id: uid + "-ex" }, t.searchEx), status, listHead, list);
  const canvas = h("canvas", { role: "img", "aria-label": summary });
  const view = h("div", { class: "nf-view", tabindex: "0", role: "group", "aria-label": t.viewLabel, "aria-describedby": uid + "-hint" }, canvas);
  const btn = (cls_, label, svg) => { const b = h("button", { type: "button", class: "nf-btn " + cls_, "aria-label": label, title: label }); b.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${svg}</svg>`; return b; };
  const bIn = btn("nf-in", t.zoomIn, '<path d="M12 5v14M5 12h14"/>');
  const bOut = btn("nf-out", t.zoomOut, '<path d="M5 12h14"/>');
  const bReset = btn("nf-reset", t.reset, '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="2.5"/>');
  const bFull = btn("nf-fullbtn", t.full, '<path d="M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5"/>');
  bFull.setAttribute("aria-pressed", "false");
  const ctl = h("div", { class: "nf-ctl", role: "group", "aria-label": t.controls }, bIn, bOut, bReset, bFull);
  const bClose = h("button", { type: "button", class: "nf-close", hidden: true }, t.exitFull);
  const tip = h("div", { class: "nf-tip", hidden: true });
  const yearEl = h("div", { class: "nf-yearnow", "aria-hidden": "true" });
  const stage = h("div", { class: "nf-stage" }, view, ctl, bClose, yearEl, tip);
  const hint = h("p", { class: "nf-hint", id: uid + "-hint" });
  const C = readColors();
  const typeBtns = CL.map((c, ci) => {
    const b = h("button", { type: "button", class: "nf-type", "aria-pressed": "true", style: `--c:${C.clsHex[ci]}` },
      h("i", { class: "nf-sw", "aria-hidden": "true" }), h("span", {}, t.classes[c]), h("bdi", { class: "nf-n" }, N(C0.byClass[c])));
    return b;
  });
  const legend = h("div", { class: "nf-legend" },
    h("p", { class: "nf-lh", id: uid + "-lt" }, t.legendTypes),
    h("div", { class: "nf-types", role: "group", "aria-labelledby": uid + "-lt", "aria-describedby": uid + "-lth" }, typeBtns),
    h("p", { class: "nf-note", id: uid + "-lth" }, t.legendHint),
    h("p", { class: "nf-lh" }, t.legendLinks),
    h("ul", { class: "nf-edges" }, j.edgeClasses.map((c, ci) => h("li", { style: `--c:${C.edgeHex[ci]}` }, h("i", { class: "nf-ln nf-ln-" + c, "aria-hidden": "true" }), h("span", {}, t.edgeClasses[c]), h("bdi", { class: "nf-n" }, N(chg[c]))))),
    h("p", { class: "nf-note" }, t.linksHint),
    h("p", { class: "nf-note nf-size" }, dotsIcon(), t.sizeNote),
    h("p", { class: "nf-note nf-ring" }, paleIcon(), t.ringNote(Y_(ring.y0), Y_(ring.y1))));
  const topIdx = Array.from({ length: n }, (_, i) => i).filter((i) => deg[i]).sort((a, b) => deg[b] - deg[a] || a - b).slice(0, TOP_N);
  const table = h("table", { class: "nf-table" },
    h("thead", {}, h("tr", {}, t.tableHead.map((x, i) => h("th", { scope: "col", class: i > 1 ? "num" : null }, x)))),
    h("tbody", {}, topIdx.map((i) => h("tr", {},
      h("td", {}, h("a", { href: href(idOf(i)) }, h("bdi", {}, nameOf(i)))),
      h("td", {}, typeName(j.types[type[i]], lang)),
      h("td", { class: "num" }, D.year[i] ? Y_(D.year[i]) : t.noYear),
      h("td", { class: "num" }, N(deg[i]))))));
  const alt = h("div", { class: "nf-alt" }, h("p", { class: "nf-sum" }, summary),
    h("details", { class: "nf-top" }, h("summary", {}, t.tableTitle(N(topIdx.length))), h("div", { class: "nf-scroll" }, table)));
  const side = h("div", { class: "nf-side" }, legend);
  const main = h("div", { class: "nf-main" }, stage, hint);
  root.append(title, def, h("div", { class: "nf-grid" }, form, main, side), alt);
  const ctx = canvas.getContext("2d", { alpha: false });

  function dotsIcon() {
    const i = h("i", { class: "nf-dots", "aria-hidden": "true" });
    i.innerHTML = `<svg viewBox="0 0 30 12"><circle cx="3" cy="6" r="1.6"/><circle cx="11" cy="6" r="3"/><circle cx="23" cy="6" r="5"/></svg>`;
    return i;
  }
  function paleIcon() {
    const i = h("i", { class: "nf-pale", "aria-hidden": "true" });
    let c = "";
    for (let r = 0; r < 2; r++) for (let q = 0; q < 6; q++) c += `<rect x="${q * 5 + (r ? 2.5 : 0)}" y="${r * 6}" width="3" height="3" fill="${C.paleHex[(q + r) % 4]}"/>`;
    i.innerHTML = `<svg viewBox="0 0 30 12">${c}</svg>`;
    return i;
  }
  function readColors() {
    const s = getComputedStyle(root), v = (name, fb) => s.getPropertyValue(name).trim() || fb;
    const surface = parseColor(v("--nf-surface", FALLBACK.surface), FALLBACK.surface);
    const clsRGB = ["--viz-s1", "--viz-s2", "--viz-s3", "--viz-s4", "--nf-other"].map((p, i) => parseColor(v(p, FALLBACK.cls[i]), FALLBACK.cls[i]));
    const edgeRGB = ["--viz-edge-change", "--viz-repealed", "--viz-edge-ref"].map((p, i) => parseColor(v(p, FALLBACK.edge[i]), FALLBACK.edge[i]));
    const pale = clsRGB.map((c) => mix(c, surface, ISO_MIX)), dimOf = (c) => mix(c, surface, DIM);
    const u32 = (c) => ((255 << 24) | (Math.round(c[2]) << 16) | (Math.round(c[1]) << 8) | Math.round(c[0])) >>> 0;
    return {
      surface: hex(surface), ink: v("--nf-ink", FALLBACK.ink), ink2: v("--nf-ink-2", FALLBACK.ink2), font: s.fontFamily || "system-ui, sans-serif",
      clsHex: clsRGB.map(hex), paleHex: pale.map(hex), edgeHex: edgeRGB.map(hex), lkDimHex: clsRGB.map((c) => hex(dimOf(c))), isoDimHex: pale.map((c) => hex(dimOf(c))),
      u: { bg: u32(surface), iso: pale.map(u32), isoDim: pale.map((c) => u32(dimOf(c))), lk: clsRGB.map(u32), lkDim: clsRGB.map((c) => u32(dimOf(c))) },
    };
  }

  let W = 0, H = 0, dpr = 1, fitK = 1, SZ = 1, raf = 0;
  const V = { x: j.world / 2, y: j.world / 2, k: 1 };
  let touched = false, full = false, returnFocus = null;
  let hoverI = -1, sel = -1, selPinned = false;
  const hidden = new Uint8Array(nCl);
  let mark = null, matchList = [];
  let intro = !matchMedia("(prefers-reduced-motion: reduce)").matches, introThr = -1, introRaf = 0, introStarted = false;
  let lastType = "mouse";
  const Rw = ring.r1 + ring.tmax;

  const rIsoAt = (zf) => Math.min(30, 0.62 * SZ * zf);
  const rAAt = (zf) => 0.9 * SZ * zf, rBAt = (zf) => 0.36 * SZ * zf;
  const zfOf = (k) => Math.pow(k / fitK, 0.55);
  const clampK = (k) => Math.max(fitK * 0.8, Math.min(fitK * 60, k));
  const req = () => { if (!raf) raf = requestAnimationFrame(draw); };
  const toScreen = (i) => [(X[i] - V.x) * V.k + W / 2, (Y[i] - V.y) * V.k + H / 2];

  const labelFs = () => Math.max(10, Math.min(12.5, Math.min(W, H) / 52));
  function fit() {
    const fs = labelFs(), padX = fs * 2.6 + 16, padY = fs * 1.3 + 16;
    return Math.max(1e-4, Math.min((W / 2 - padX) / Rw, (H / 2 - padY) / Rw));
  }
  function resize() {
    const w = view.clientWidth, hh = view.clientHeight;
    if (!w || !hh) return;
    const old = fitK;
    W = w; H = hh; dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    canvas.style.width = W + "px"; canvas.style.height = H + "px";
    fitK = fit(); SZ = Math.max(0.72, Math.min(1.25, Math.min(W, H) / 640));
    if (!touched) { V.k = fitK; V.x = V.y = j.world / 2; } else V.k = clampK(V.k * fitK / old);
    L.key = "";
    hideTipIfTransient();
    draw();
  }

  const TINY = 1.5;
  const layer = document.createElement("canvas"), lctx = layer.getContext("2d", { alpha: false });
  let limg = null, lbuf = null, settle = 0, markVer = 0;
  const L = { k: 0, x: 0, y: 0, w: 0, h: 0, key: "" };
  const stateKey = (dim, thr) => `${dim ? 1 : 0}|${hidden.join("")}|${thr}|${markVer}|${W}x${H}@${dpr}`;
  const settleSoon = () => { clearTimeout(settle); settle = setTimeout(() => { settle = 0; L.key = ""; req(); }, 140); };

  function draw() {
    raf = 0;
    if (!W || !H) return;
    const t0 = performance.now();
    const thr = intro ? introThr : 255, focus = hoverI >= 0 ? hoverI : sel, dim = focus >= 0 || !!mark;
    const key = stateKey(dim, thr), k = V.k, Wd = canvas.width, Hd = canvas.height;
    let s = 1, dx = 0, dy = 0;
    const place = () => {
      s = k / L.k;
      dx = (L.x - V.x) * k * dpr + Wd / 2 - L.w * dpr * s / 2;
      dy = (L.y - V.y) * k * dpr + Hd / 2 - L.h * dpr * s / 2;
    };
    if (key !== L.key || !L.k) renderLayer(key, dim, thr);
    else {
      place();
      const zoomed = Math.abs(s - 1) > 1e-6;
      const covers = dx <= 0.5 && dy <= 0.5 && dx + L.w * dpr * s >= Wd - 0.5 && dy + L.h * dpr * s >= Hd - 0.5;
      if (zoomed ? !(settle && s > 0.4 && s < 2.5) : !covers) renderLayer(key, dim, thr);
    }
    place();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    if (Math.abs(s - 1) < 1e-6) ctx.drawImage(layer, Math.round(dx), Math.round(dy));
    else {
      ctx.fillStyle = C.surface; ctx.fillRect(0, 0, Wd, Hd);
      ctx.drawImage(layer, dx, dy, L.w * dpr * s, L.h * dpr * s);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    if (focus >= 0 && !hidden[cls[focus]]) highlight(focus);
    if (!intro && introStarted && !root.dataset.ready) root.dataset.ready = "1";
    if (globalThis.__nfPerf) globalThis.__nfPerf.push(performance.now() - t0);
  }

  function renderLayer(key, dim, thr) {
    const w = W + 2 * Math.round(W * 0.35), h = H + 2 * Math.round(H * 0.35), wd = Math.round(w * dpr), hd = Math.round(h * dpr);
    if (layer.width !== wd || layer.height !== hd) { layer.width = wd; layer.height = hd; limg = lctx.createImageData(wd, hd); lbuf = new Uint32Array(limg.data.buffer); }
    Object.assign(L, { k: V.k, x: V.x, y: V.y, w, h, key });
    const c = lctx, k = V.k, vx = V.x, vy = V.y, hw = w / 2, hh = h / 2;
    const mg = 40 / k, wx0 = vx - hw / k - mg, wx1 = vx + hw / k + mg, wy0 = vy - hh / k - mg, wy1 = vy + hh / k + mg;
    const zf = zfOf(k), rIso = rIsoAt(zf), rA = rAAt(zf), rB = rBAt(zf);
    const kd = k * dpr, ox = hw * dpr - vx * kd, oy = hh * dpr - vy * kd;
    lbuf.fill(C.u.bg);
    const put = (i, sz, col) => {
      let x0 = Math.round(X[i] * kd + ox - sz / 2), y0 = Math.round(Y[i] * kd + oy - sz / 2), x1 = x0 + sz, y1 = y0 + sz;
      if (x1 <= 0 || y1 <= 0 || x0 >= wd || y0 >= hd) return;
      if (x0 < 0) x0 = 0; if (y0 < 0) y0 = 0; if (x1 > wd) x1 = wd; if (y1 > hd) y1 = hd;
      for (let yy = y0; yy < y1; yy++) { const row = yy * wd; for (let xx = x0; xx < x1; xx++) lbuf[row + xx] = col; }
    };
    for (let ci = 0; ci < nCl; ci++) {
      if (hidden[ci]) continue;
      if (rIso < TINY) {
        const G_ = groups[ci].iso, col = dim ? C.u.isoDim[ci] : C.u.iso[ci], sz = Math.max(1, Math.round(2 * rIso * dpr));
        for (let q = 0; q < G_.length; q++) { const i = G_[q]; if (yIdx[i] <= thr) put(i, sz, col); }
      }
      const G_ = groups[ci].lk, col = dim ? C.u.lkDim[ci] : C.u.lk[ci];
      for (let q = G_.length - 1; q >= 0; q--) {
        const i = G_[q], r = rA + rB * sq[i];
        if (r >= TINY) break;
        if (yIdx[i] <= thr) put(i, Math.max(1, Math.round(2 * r * dpr)), col);
      }
    }
    c.putImageData(limg, 0, 0);
    c.setTransform(dpr, 0, 0, dpr, 0, 0);
    c.globalAlpha = 1;
    drawTicks(c, k, vx, vy, hw, hh);
    if (rIso >= TINY) for (let ci = 0; ci < nCl; ci++) {
      if (hidden[ci]) continue;
      const G_ = groups[ci].iso;
      c.fillStyle = dim ? C.isoDimHex[ci] : C.paleHex[ci];
      c.beginPath();
      for (let q = 0; q < G_.length; q++) {
        const i = G_[q]; if (yIdx[i] > thr) continue;
        const x = X[i], y = Y[i]; if (x < wx0 || x > wx1 || y < wy0 || y > wy1) continue;
        const sx = (x - vx) * k + hw, sy = (y - vy) * k + hh;
        c.moveTo(sx + rIso, sy); c.arc(sx, sy, rIso, 0, TAU);
      }
      c.fill();
    }
    if (!intro) {
      c.lineWidth = 1 / dpr;
      for (const ec of EDGE_ORDER) {
        const E = byEC[ec];
        c.strokeStyle = C.edgeHex[ec]; c.globalAlpha = EDGE_ALPHA[ec] * (dim ? 0.3 : 1);
        c.beginPath();
        for (let q = 0; q < E.length; q++) {
          const e = E[q], a = EA[e], b = EB[e];
          if (hidden[cls[a]] || hidden[cls[b]]) continue;
          const xa = X[a], ya = Y[a], xb = X[b], yb = Y[b];
          if ((xa < wx0 && xb < wx0) || (xa > wx1 && xb > wx1) || (ya < wy0 && yb < wy0) || (ya > wy1 && yb > wy1)) continue;
          c.moveTo((xa - vx) * k + hw, (ya - vy) * k + hh); c.lineTo((xb - vx) * k + hw, (yb - vy) * k + hh);
        }
        c.stroke();
      }
      c.globalAlpha = 1;
    }
    for (let ci = 0; ci < nCl; ci++) {
      if (hidden[ci]) continue;
      const G_ = groups[ci].lk;
      c.fillStyle = dim ? C.lkDimHex[ci] : C.clsHex[ci];
      c.beginPath();
      let any = false;
      for (let q = 0; q < G_.length; q++) {
        const i = G_[q], r = rA + rB * sq[i];
        if (r < TINY) break;
        if (yIdx[i] > thr) continue;
        const x = X[i], y = Y[i]; if (x < wx0 || x > wx1 || y < wy0 || y > wy1) continue;
        const sx = (x - vx) * k + hw, sy = (y - vy) * k + hh;
        c.moveTo(sx + r, sy); c.arc(sx, sy, r, 0, TAU); any = true;
      }
      if (any) c.fill();
    }
    if (mark) for (const i of matchList) {
      if (hidden[cls[i]] || yIdx[i] > thr) continue;
      const x = X[i], y = Y[i]; if (x < wx0 || x > wx1 || y < wy0 || y > wy1) continue;
      disc(c, (x - vx) * k + hw, (y - vy) * k + hh, Math.max(2.2, deg[i] ? rA + rB * sq[i] : rIso), C.clsHex[cls[i]], true);
    }
  }

  function disc(c, sx, sy, r, col, ringed) {
    c.fillStyle = col; c.beginPath(); c.arc(sx, sy, r, 0, TAU); c.fill();
    if (ringed) { c.strokeStyle = C.ink; c.lineWidth = 1.4; c.beginPath(); c.arc(sx, sy, r + 1.6, 0, TAU); c.stroke(); }
  }
  function highlight(f) {
    const zf = zfOf(V.k), rIso = rIsoAt(zf), rA = rAAt(zf), rB = rBAt(zf);
    const rad = (i) => (deg[i] ? rA + rB * sq[i] : rIso);
    const [ax, ay] = toScreen(f);
    ctx.lineWidth = Math.max(1.2, Math.min(2.4, 1.1 * zf));
    for (const ec of EDGE_ORDER) {
      ctx.strokeStyle = ec === 2 ? C.ink2 : C.edgeHex[ec];
      ctx.beginPath();
      for (let q = start[f]; q < start[f + 1]; q++) {
        if (EC[adjE[q]] !== ec) continue;
        const o = adjN[q]; if (hidden[cls[o]]) continue;
        const [bx, by] = toScreen(o);
        ctx.moveTo(ax, ay); ctx.lineTo(bx, by);
      }
      ctx.stroke();
    }
    for (let q = start[f]; q < start[f + 1]; q++) {
      const o = adjN[q]; if (hidden[cls[o]]) continue;
      const [sx, sy] = toScreen(o);
      if (sx > -40 && sx < W + 40 && sy > -40 && sy < H + 40) disc(ctx, sx, sy, Math.max(1.6, rad(o)), C.clsHex[cls[o]], false);
    }
    const r = Math.max(1.6, rad(f));
    disc(ctx, ax, ay, r, C.clsHex[cls[f]], false);
    ctx.strokeStyle = C.ink; ctx.lineWidth = 2;
    ctx.beginPath(); ctx.arc(ax, ay, Math.max(r, 3) + 3, 0, TAU); ctx.stroke();
  }


  function drawTicks(c, k, vx, vy, hw, hh) {
    const cx = (j.world / 2 - vx) * k + hw, cy = (j.world / 2 - vy) * k + hh, R = Rw * k;
    c.font = `500 ${labelFs()}px ${C.font}`;
    c.fillStyle = C.ink2; c.strokeStyle = C.ink2; c.lineWidth = 1;
    const years = [ring.y0];
    for (let y = Math.ceil((ring.y0 + 4) / 10) * 10; y <= ring.y1 - 4; y += 10) years.push(y);
    years.push(ring.y1);
    c.direction = "ltr";
    for (const y of years) {
      const a = ring.a0 + (y - ring.y0 + 0.5) * ring.da, sn = Math.sin(a), cs_ = -Math.cos(a);
      const x1 = cx + sn * (R + 3), y1 = cy + cs_ * (R + 3), x2 = cx + sn * (R + 8), y2 = cy + cs_ * (R + 8);
      if (Math.max(x1, x2) < -40 || Math.min(x1, x2) > 2 * hw + 40 || Math.max(y1, y2) < -40 || Math.min(y1, y2) > 2 * hh + 40) continue;
      c.beginPath(); c.moveTo(x1, y1); c.lineTo(x2, y2); c.stroke();
      c.textAlign = sn > 0.35 ? "left" : sn < -0.35 ? "right" : "center";
      c.textBaseline = cs_ < -0.35 ? "bottom" : cs_ > 0.35 ? "top" : "middle";
      c.fillText(String(y), cx + sn * (R + 11), cy + cs_ * (R + 11));
    }
    if (ring.gap && C0.noYearIsolated) {
      const r = (ring.r1 + ring.gap.t) * k + 6;
      c.direction = dir; c.textAlign = "center"; c.textBaseline = "bottom";
      c.fillText(t.noYear, cx, cy - r);
      c.direction = "ltr";
    }
  }

  function startIntro() {
    if (introStarted) return;
    introStarted = true;
    if (!intro) { req(); return; }
    const t0 = performance.now(), DUR = 1500;
    yearEl.classList.add("on");
    const step = (now) => {
      const p = Math.min(1, (now - t0) / DUR);
      introThr = Math.floor(p * (D.nYears + 0.999));
      yearEl.textContent = String(Math.min(ring.y1, ring.y0 + introThr));
      draw();
      if (p < 1 && intro) introRaf = requestAnimationFrame(step); else endIntro();
    };
    introRaf = requestAnimationFrame(step);
  }
  function endIntro() {
    if (introRaf) cancelAnimationFrame(introRaf);
    introRaf = 0; intro = false; introStarted = true; yearEl.classList.remove("on");
    req();
  }

  function pick(sx, sy, tol) {
    if (!W) return -1;
    const k = V.k, wx = V.x + (sx - W / 2) / k, wy = V.y + (sy - H / 2) / k;
    const zf = zfOf(k), rIso = rIsoAt(zf), rA = rAAt(zf), rB = rBAt(zf);
    const R = (rA + rB * D.maxSq + tol) / k;
    const gx0 = Math.max(0, ((wx - R) / cs) | 0), gx1 = Math.min(G - 1, ((wx + R) / cs) | 0);
    const gy0 = Math.max(0, ((wy - R) / cs) | 0), gy1 = Math.min(G - 1, ((wy + R) / cs) | 0);
    const thr = intro ? introThr : 255;
    let best = -1, bs = Infinity;
    for (let gy = gy0; gy <= gy1; gy++) for (let gx = gx0; gx <= gx1; gx++) {
      const c = gy * G + gx;
      for (let q = cStart[c]; q < cStart[c + 1]; q++) {
        const i = cItems[q];
        if (hidden[cls[i]] || yIdx[i] > thr) continue;
        const dx = (X[i] - wx) * k, dy = (Y[i] - wy) * k, d = Math.sqrt(dx * dx + dy * dy), r = deg[i] ? rA + rB * sq[i] : rIso;
        if (d > r + tol) continue;
        const score = d - r - (mark && mark[i] ? 6 : 0);
        if (score < bs) { bs = score; best = i; }
      }
    }
    return best;
  }

  let tipI = -1, tipPinned = false;
  function showTip(i, pinned) {
    tipI = i; tipPinned = pinned;
    const tl = TITLES ? TITLES.list[i] : "";
    const tlang = ed[i] ? "ar" : "fr";
    const nb = [0, 0, 0];
    for (let q = start[i]; q < start[i + 1]; q++) nb[EC[adjE[q]]]++;
    tip.replaceChildren(...[
      h("p", { class: "nf-tip-name", style: `--c:${C.clsHex[cls[i]]}` }, h("i", { class: "nf-sw", "aria-hidden": "true" }), h("bdi", {}, nameOf(i))),
      tl ? h("p", { class: "nf-tip-title", lang: tlang, dir: tlang === "ar" ? "rtl" : "ltr" }, tl) : null,
      h("p", { class: "nf-tip-meta" }, yearTxt(i)),
      h("p", { class: "nf-tip-meta" }, deg[i] ? t.links(N(deg[i]), N(nb[2]), N(nb[0]), N(nb[1])) : t.noLinks),
      pinned ? h("p", { class: "nf-tip-act" }, h("a", { href: href(idOf(i)) }, t.open)) : null,
      pinned && lastType !== "touch" ? null : h("p", { class: "nf-tip-foot" }, pinned ? t.tapAgain : t.clickOpen)].filter(Boolean));
    tip.classList.toggle("pinned", pinned);
    tip.hidden = false;
    placeTip(i);
    if (!TITLES) ensureTitles().then(() => { if (tipI === i && !tip.hidden) showTip(i, tipPinned); }, () => {});
  }
  function placeTip(i) {
    const [sx, sy] = toScreen(i);
    if (sx < 0 || sx > W || sy < 0 || sy > H) { tip.hidden = true; return; }
    const tw = tip.offsetWidth, th = tip.offsetHeight, gap = 14;
    const cx = (l) => Math.max(6, Math.min(W - tw - 6, l)), cy = (t_) => Math.max(6, Math.min(H - th - 6, t_));
    const boxes = [ctl, bClose].filter((b) => !b.hidden).map((b) => [b.offsetLeft - 4, b.offsetTop - 4, b.offsetLeft + b.offsetWidth + 4, b.offsetTop + b.offsetHeight + 4]);
    boxes.push([sx - 10, sy - 10, sx + 10, sy + 10]);
    const clear = ([l, t_]) => boxes.every(([x0, y0, x1, y1]) => l >= x1 || l + tw <= x0 || t_ >= y1 || t_ + th <= y0);
    const left = cx(sx - tw / 2);
    const tries = [[left, sy - th - gap], [left, sy + gap]].filter(([, t_]) => t_ >= 6 && t_ + th <= H - 6);
    for (const [x0, y0, x1, y1] of boxes) tries.push([left, y0 - th - 2], [left, y1 + 2], [x0 - tw - 2, cy(sy - th / 2)], [x1 + 2, cy(sy - th / 2)]);
    let spot = tries.map(([l, t_]) => [cx(l), cy(t_)]).find(clear);
    if (!spot && tipPinned) {
      const need = sy + gap + th + 6 - H;
      if (need > 0 && sy - need >= 12) { V.y += need / V.k; req(); return placeTip(i); }
    }
    spot ||= [left, cy(sy - th - gap)];
    tip.style.left = spot[0] + "px"; tip.style.top = spot[1] + "px";
    root.dataset.sel = `${Math.round(sx)},${Math.round(sy)}`;
  }
  function hideTip() { tip.hidden = true; tipI = -1; tipPinned = false; }
  function hideTipIfTransient() { if (tipI >= 0 && !tipPinned) hideTip(); else if (tipI >= 0) placeTip(tipI); }

  function ensureTitles() {
    return loadTitles(D).catch((e) => { console.warn("netFull titles:", e); throw e; });
  }

  function setHover(i) { if (i !== hoverI) { hoverI = i; req(); } }
  function select(i, pinned) {
    sel = i; selPinned = pinned && i >= 0;
    if (i >= 0) showTip(i, pinned); else hideTip();
    req();
  }
  function go(i) { location.hash = href(idOf(i)); }

  function zoomAt(sx, sy, f) {
    const wx = V.x + (sx - W / 2) / V.k, wy = V.y + (sy - H / 2) / V.k;
    V.k = clampK(V.k * f);
    V.x = wx - (sx - W / 2) / V.k; V.y = wy - (sy - H / 2) / V.k;
    clampCentre(); touched = true; endIntro(); settleSoon(); afterMove();
  }
  function clampCentre() {
    const lim = j.world / 2 + Rw * 0.2, c = j.world / 2;
    V.x = Math.max(c - lim, Math.min(c + lim, V.x)); V.y = Math.max(c - lim, Math.min(c + lim, V.y));
  }
  function afterMove() { if (tipI >= 0) (tipPinned ? placeTip(tipI) : hideTip()); req(); }
  function reset() { V.k = fitK; V.x = V.y = j.world / 2; touched = false; endIntro(); afterMove(); }
  function centreOn(i, k) {
    V.k = clampK(Math.max(V.k, k)); V.x = X[i]; V.y = Y[i] - (H < 560 ? 0.18 * H : 0) / V.k; touched = true; endIntro();
  }

  const P = new Map();
  let gest = null, lastTap = null;
  const local = (e) => { const r = view.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
  const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y) || 1;
  function onDown(e) {
    if (e.pointerType === "mouse" && e.button !== 0) return;
    lastType = e.pointerType || "mouse";
    if (document.activeElement !== view) view.focus({ preventScroll: true });
    const p = local(e);
    P.set(e.pointerId, p);
    if (e.pointerType !== "touch") { try { view.setPointerCapture(e.pointerId); } catch {} }
    if (P.size === 1) gest = { type: "tap", x0: p.x, y0: p.y, vx: V.x, vy: V.y, t0: performance.now() };
    else if (P.size === 2) {
      const [a, b] = [...P.values()], mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
      gest = { type: "pinch", d0: dist(a, b), k0: V.k, wx: V.x + (mx - W / 2) / V.k, wy: V.y + (my - H / 2) / V.k };
      endIntro(); hideTipIfTransient();
    }
  }
  function onMove(e) {
    const p = local(e);
    if (!P.has(e.pointerId)) { if (e.pointerType === "mouse" && !intro) hover(p); return; }
    P.set(e.pointerId, p);
    if (!gest) return;
    if (gest.type === "pinch" && P.size >= 2) {
      const [a, b] = [...P.values()], mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
      V.k = clampK(gest.k0 * dist(a, b) / gest.d0);
      V.x = gest.wx - (mx - W / 2) / V.k; V.y = gest.wy - (my - H / 2) / V.k;
      clampCentre(); touched = true; settleSoon(); afterMove();
    } else if (gest.type === "tap" || gest.type === "pan") {
      const dx = p.x - gest.x0, dy = p.y - gest.y0;
      if (gest.type === "tap" && Math.hypot(dx, dy) < (e.pointerType === "touch" ? 10 : 4)) return;
      if (e.pointerType === "touch" && !full) { gest.type = "none"; return; }
      if (gest.type === "tap") { endIntro(); view.classList.add("nf-grabbing"); setHover(-1); }
      gest.type = "pan";
      V.x = gest.vx - dx / V.k; V.y = gest.vy - dy / V.k;
      clampCentre(); touched = true; afterMove();
    }
  }
  function onUp(e) {
    if (!P.has(e.pointerId)) return;
    const p = local(e), g = gest;
    P.delete(e.pointerId);
    if (P.size === 1 && g && g.type === "pinch") {
      const [q] = [...P.values()];
      gest = { type: full || lastType !== "touch" ? "pan" : "none", x0: q.x, y0: q.y, vx: V.x, vy: V.y };
      return;
    }
    if (P.size === 0) {
      view.classList.remove("nf-grabbing"); gest = null;
      if (g && g.type === "tap" && e.type === "pointerup") tap(p, e.pointerType || "mouse");
    }
  }
  function tap(p, ptype) {
    if (intro) endIntro();
    if (ptype === "touch") {
      const now = performance.now(), dbl = lastTap && now - lastTap.t < 320 && Math.hypot(p.x - lastTap.x, p.y - lastTap.y) < 30;
      lastTap = dbl ? null : { t: now, x: p.x, y: p.y };
      if (dbl) { zoomAt(p.x, p.y, 2); return; }
      const i = pick(p.x, p.y, 14);
      if (i < 0) { select(-1); return; }
      if (sel === i && selPinned) { go(i); return; }
      select(i, true);
      return;
    }
    const i = pick(p.x, p.y, 4);
    if (i >= 0) go(i);
    else if (sel >= 0) select(-1);
  }
  function hover(p) {
    const i = pick(p.x, p.y, 4);
    view.classList.toggle("nf-over", i >= 0);
    if (i === hoverI) return;
    setHover(i);
    if (i >= 0) showTip(i, false);
    else if (sel >= 0) showTip(sel, selPinned);
    else hideTip();
  }
  function onLeave(e) {
    if (e.pointerType !== "mouse" || P.size) return;
    view.classList.remove("nf-over");
    setHover(-1);
    if (sel >= 0) showTip(sel, selPinned); else hideTip();
  }
  function onWheel(e) {
    if (!(e.ctrlKey || e.metaKey || full || document.activeElement === view)) return;
    e.preventDefault();
    const dy = e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? H : 1);
    const p = local(e);
    zoomAt(p.x, p.y, Math.exp(-dy * (e.ctrlKey ? 0.01 : 0.002)));
  }
  function onDbl(e) {
    if (lastType === "touch") return;
    e.preventDefault();
    const p = local(e);
    if (pick(p.x, p.y, 4) < 0) zoomAt(p.x, p.y, 2);
  }
  function onKey(e) {
    const step = Math.min(W, H) * 0.12 / V.k;
    switch (e.key) {
      case "ArrowLeft": V.x -= step; break;
      case "ArrowRight": V.x += step; break;
      case "ArrowUp": V.y -= step; break;
      case "ArrowDown": V.y += step; break;
      case "+": case "=": zoomAt(W / 2, H / 2, 1.5); e.preventDefault(); return;
      case "-": case "_": zoomAt(W / 2, H / 2, 1 / 1.5); e.preventDefault(); return;
      case "0": reset(); e.preventDefault(); return;
      case "Escape": if (full) return; if (sel >= 0 || hoverI >= 0) { setHover(-1); select(-1); e.preventDefault(); } return;
      default: return;
    }
    e.preventDefault(); clampCentre(); touched = true; endIntro(); afterMove();
  }
  const onTouchMove = (e) => { if (full || e.touches.length > 1) e.preventDefault(); };
  const onTouchStart = (e) => { if (e.touches.length > 1) e.preventDefault(); };

  view.addEventListener("pointerdown", onDown);
  view.addEventListener("pointermove", onMove);
  view.addEventListener("pointerup", onUp);
  view.addEventListener("pointercancel", onUp);
  view.addEventListener("pointerleave", onLeave);
  view.addEventListener("wheel", onWheel, { passive: false });
  view.addEventListener("dblclick", onDbl);
  view.addEventListener("keydown", onKey);
  view.addEventListener("touchmove", onTouchMove, { passive: false });
  view.addEventListener("touchstart", onTouchStart, { passive: false });
  stage.addEventListener("pointerenter", () => { if (!TITLES) ensureTitles().catch(() => {}); }, { once: true });
  view.addEventListener("focus", () => { if (!TITLES) ensureTitles().catch(() => {}); }, { once: true });
  bIn.addEventListener("click", () => zoomAt(W / 2, H / 2, 1.6));
  bOut.addEventListener("click", () => zoomAt(W / 2, H / 2, 1 / 1.6));
  bReset.addEventListener("click", reset);
  bFull.addEventListener("click", () => (full ? exitFull() : enterFull()));
  bClose.addEventListener("click", exitFull);

  const coarse = matchMedia("(hover: none) and (pointer: coarse)");
  function setHint() { hint.textContent = coarse.matches ? (full ? t.hintFullTouch : t.hintTouch) : t.hint; }
  function enterFull() {
    if (full) return;
    full = true; returnFocus = document.activeElement; endIntro();
    root.classList.add("nf-full"); document.documentElement.classList.add("nf-lock");
    bFull.setAttribute("aria-pressed", "true"); bClose.hidden = false; setHint();
    view.focus({ preventScroll: true });
  }
  function exitFull() {
    if (!full) return;
    full = false;
    root.classList.remove("nf-full"); document.documentElement.classList.remove("nf-lock");
    bFull.setAttribute("aria-pressed", "false"); bClose.hidden = true; setHint();
    const back = returnFocus && returnFocus.isConnected && returnFocus !== bClose ? returnFocus : bFull;
    back.focus({ preventScroll: true });
    returnFocus = null;
  }
  root.addEventListener("keydown", (e) => {
    if (!full) return;
    if (e.key === "Escape") { e.preventDefault(); exitFull(); return; }
    if (e.key !== "Tab") return;
    const f = [...root.querySelectorAll("button, input, a[href], summary, [tabindex='0']")].filter((x) => !x.hidden && x.offsetParent !== null && !x.closest("[hidden]"));
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  typeBtns.forEach((b, c) => b.addEventListener("click", () => {
    hidden[c] = hidden[c] ? 0 : 1;
    b.setAttribute("aria-pressed", hidden[c] ? "false" : "true");
    if (sel >= 0 && hidden[cls[sel]]) select(-1);
    if (hoverI >= 0 && hidden[cls[hoverI]]) setHover(-1);
    req();
  }));

  let sTimer = 0, sSeq = 0;
  const listN = () => (matchMedia("(max-width: 63.99rem)").matches ? 5 : 8);
  function parseQuery(q) {
    let s = norm(q).replace(/[٠-٩]/g, (d) => String(d.charCodeAt(0) - 0x660)).replace(/[۰-۹]/g, (d) => String(d.charCodeAt(0) - 0x6F0));
    const nums = [];
    const m = /(\d{1,6})\s*[-\/.‐–]\s*(\d{1,6})/.exec(s) || /(?<!\d)(\d{1,6})\s+(\d{1,6})(?!\d)/.exec(s);
    const four = (v) => v.length === 4 && /^(19|20)\d\d$/.test(v);
    const yy = (v) => (+v >= 50 ? 1900 + +v : 2000 + +v);
    if (m) {
      const [, a, b] = m;
      if (four(a)) nums.push([+b, +a]);
      else if (four(b)) nums.push([+a, +b]);
      else { if (a.length <= 2) nums.push([+b, yy(a)]); if (b.length <= 2) nums.push([+a, yy(b)]); }
      s = s.slice(0, m.index) + " " + s.slice(m.index + m[0].length);
    }
    const toks = s.split(/[^\p{L}\p{N}]+/u).filter(Boolean);
    const types = new Set(), words = [];
    for (const w of toks) {
      if (/^\d+$/.test(w)) { if (!m && !nums.length) nums.push([+w, null]); else words.push(w); continue; }
      const ty = Object.keys(TYPE_WORDS).find((k) => TYPE_WORDS[k].includes(w));
      if (ty) { types.add(j.types.indexOf(ty)); continue; }
      if (w.length >= 2 && !STOP.has(w)) words.push(w);
    }
    return { nums, types, words };
  }
  async function runSearch() {
    const seq = ++sSeq, q = input.value.trim();
    btnClear.hidden = !q;
    if (!q) { mark = null; matchList = []; markVer++; status.textContent = ""; list.replaceChildren(); listHead.hidden = true; req(); return; }
    const Q = parseQuery(q);
    if (Q.words.length && !TITLES) {
      status.textContent = t.loadingTitles;
      try { await ensureTitles(); } catch { if (seq === sSeq) status.textContent = t.titlesFailed; return; }
      if (seq !== sSeq) return;
    }
    if (!Q.nums.length && !Q.words.length && !Q.types.size) { mark = null; matchList = []; markVer++; status.textContent = t.noMatch; list.replaceChildren(); listHead.hidden = true; req(); return; }
    const res = [];
    for (let i = 0; i < n; i++) {
      if (Q.types.size && !Q.types.has(type[i])) continue;
      if (Q.nums.length) {
        const y = yearOf(i);
        if (!Q.nums.some(([nn, yr]) => (D.canon[i] === nn || D.rawNo[i] === nn) && (yr == null || y === yr))) continue;
      }
      if (Q.words.length) { const s = TITLES.normed[i]; if (!s || !Q.words.every((w) => s.includes(w))) continue; }
      res.push(i);
    }
    res.sort((a, b) => deg[b] - deg[a] || D.year[b] - D.year[a] || a - b);
    matchList = res; markVer++;
    mark = res.length ? new Uint8Array(n) : null;
    for (const i of res) mark[i] = 1;
    if (!res.length) mark = new Uint8Array(n);
    status.textContent = res.length ? t.matches(N(res.length)) : t.noMatch;
    listHead.hidden = res.length <= listN();
    list.replaceChildren(...res.slice(0, listN()).map((i) => {
      const name = nameOf(i), tl = TITLES ? TITLES.list[i] : "", tlang = ed[i] ? "ar" : "fr";
      const b = h("button", { type: "button", class: "nf-show", "aria-label": `${t.show}: ${name}` }, t.showShort);
      b.addEventListener("click", () => showText(i));
      return h("li", {},
        h("a", { href: href(idOf(i)), class: "nf-hit" }, h("bdi", {}, name)), b,
        h("span", { class: "nf-hit-m" }, h("span", { class: "nf-hit-y" }, D.year[i] ? Y_(D.year[i]) : t.noYear),
          tl ? h("span", { class: "nf-hit-t", lang: tlang, dir: tlang === "ar" ? "rtl" : "ltr" }, tl.length > 80 ? tl.slice(0, 78).replace(/\s+\S*$/, "") + " …" : tl) : null));
    }));
    req();
  }
  function showText(i) {
    if (hidden[cls[i]]) { hidden[cls[i]] = 0; typeBtns[cls[i]].setAttribute("aria-pressed", "true"); }
    centreOn(i, fitK * (deg[i] ? 7 : 12));
    stage.scrollIntoView({ block: "nearest" });
    setHover(-1); select(i, true);
  }
  input.addEventListener("input", () => { clearTimeout(sTimer); btnClear.hidden = !input.value; sTimer = setTimeout(runSearch, 160); });
  input.addEventListener("focus", () => { if (!TITLES) ensureTitles().catch(() => {}); }, { once: true });
  form.addEventListener("submit", (e) => { e.preventDefault(); clearTimeout(sTimer); runSearch(); });
  btnClear.addEventListener("click", () => { input.value = ""; clearTimeout(sTimer); runSearch(); select(-1); input.focus(); });

  setHint();
  coarse.addEventListener?.("change", setHint);
  const ro = new ResizeObserver(() => resize());
  ro.observe(view);
  resize();
  let io = null;
  if ("IntersectionObserver" in window) {
    io = new IntersectionObserver((es) => { if (es.some((x) => x.isIntersecting)) { io.disconnect(); io = null; startIntro(); } }, { threshold: 0.25 });
    io.observe(view);
  } else startIntro();
  if (document.fonts && document.fonts.status !== "loaded") document.fonts.ready.then(() => req());

  return {
    show(id) { for (let i = 0; i < n; i++) if (idOf(i) === id) { showText(i); return true; } return false; },
    destroy() {
      ro.disconnect(); io?.disconnect(); coarse.removeEventListener?.("change", setHint);
      if (raf) cancelAnimationFrame(raf); if (introRaf) cancelAnimationFrame(introRaf);
      clearTimeout(sTimer); clearTimeout(settle);
      document.documentElement.classList.remove("nf-lock");
      root.remove();
    },
  };
}
