import { actName, ltr } from "../fmt.js";

const URL_BIN = new URL("../data/meaning-map.bin", import.meta.url).href;
const URL_JSON = new URL("../data/meaning-map.json", import.meta.url).href;
const TAU = Math.PI * 2;
const NONE = 255;
const TYPE_GROUPS = ["loi", "ordonnance", "décret", "arrêté", "décision", "other"];
const FALLBACK_SURFACE = "#FBFCFD", FALLBACK_INK = "#14213D", FALLBACK_NONE = "#7B8597";
const DIM = 0.16;
const TINY = 1.5;

let DATA = null, DATA_P = null;

function parseColor(c, fb) {
  const s = String(c || "").trim();
  let m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(s);
  if (m) { let x = m[1]; if (x.length === 3) x = x.replace(/./g, "$&$&"); return [0, 2, 4].map((i) => parseInt(x.slice(i, i + 2), 16)); }
  m = /^rgba?\(\s*([\d.]+)[\s,]+([\d.]+)[\s,]+([\d.]+)/i.exec(s);
  if (m) return [+m[1], +m[2], +m[3]];
  return fb ? parseColor(fb) : [0, 0, 0];
}
const hex = (rgb) => "#" + rgb.map((v) => Math.round(v).toString(16).padStart(2, "0")).join("");
const mix = (a, b, t) => a.map((v, i) => v * t + b[i] * (1 - t));
const u32 = (c) => ((255 << 24) | (Math.round(c[2]) << 16) | (Math.round(c[1]) << 8) | Math.round(c[0])) >>> 0;

export function parseActId(id) {
  const [base, at = ""] = String(id || "").split("@");
  const m = /^(ar|fr):([^:]+):(.+)-([^-]+)$/.exec(base);
  if (!m) return { ed: "", type: "", number: String(id || ""), year: null, at: null };
  return { ed: m[1], type: m[2], number: m[3], year: /^\d{4}$/.test(m[4]) ? m[4] : null, at: at.slice(0, 10) || null };
}

export function loadMeaningMap() {
  if (DATA) return Promise.resolve(DATA);
  DATA_P ??= (async () => {
    const t0 = performance.now();
    const [rb, rj] = await Promise.all([fetch(URL_BIN), fetch(URL_JSON)]);
    if (!rb.ok) throw new Error(`${rb.status} ${URL_BIN}`);
    if (!rj.ok) throw new Error(`${rj.status} ${URL_JSON}`);
    const [buf, j] = await Promise.all([rb.arrayBuffer(), rj.json()]);
    const n = j.n;
    if (buf.byteLength !== n * 12) throw new Error("meaning-map.bin does not match meaning-map.json");
    const le = new Uint8Array(new Uint16Array([1]).buffer)[0] === 1;
    const dv = new DataView(buf);
    const xy = le ? new Uint16Array(buf, 0, 2 * n) : null;
    const X = new Float32Array(n), Y = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      const x = le ? xy[2 * i] : dv.getUint16(4 * i, true), y = le ? xy[2 * i + 1] : dv.getUint16(4 * i + 2, true);
      X[i] = x; Y[i] = 65535 - y;
    }
    const dom = new Uint8Array(buf, 4 * n, n), typ = new Uint8Array(buf, 5 * n, n);
    const act = !le ? Uint32Array.from({ length: n }, (_, i) => dv.getUint32(6 * n + 4 * i, true))
      : (6 * n) % 4 === 0 ? new Uint32Array(buf, 6 * n, n) : new Uint32Array(buf.slice(6 * n, 10 * n));
    const art = le ? new Uint16Array(buf, 10 * n, n) : Uint16Array.from({ length: n }, (_, i) => dv.getUint16(10 * n + 2 * i, true));
    const nD = j.domains.length;
    const D16 = new Uint8Array(n), TG = new Uint8Array(n);
    const tg = j.types.map((t) => { const k = TYPE_GROUPS.indexOf(t); return k < 0 ? TYPE_GROUPS.length - 1 : k; });
    const domCount = new Array(nD + 1).fill(0), typeCount = new Array(TYPE_GROUPS.length).fill(0);
    for (let i = 0; i < n; i++) {
      const d = dom[i] === NONE || dom[i] >= nD ? nD : dom[i];
      D16[i] = d; domCount[d]++;
      const g = tg[typ[i]] ?? TYPE_GROUPS.length - 1;
      TG[i] = g; typeCount[g]++;
    }
    const B = 512, hx = new Uint32Array(B), hy = new Uint32Array(B);
    for (let i = 0; i < n; i++) { hx[Math.min(B - 1, (X[i] / 65536 * B) | 0)]++; hy[Math.min(B - 1, (Y[i] / 65536 * B) | 0)]++; }
    const q = (h, p) => { let s = 0; const lim = p * n; for (let b = 0; b < B; b++) { s += h[b]; if (s >= lim) return (b + 0.5) * 65536 / B; } return 65535; };
    const frame = { x0: q(hx, 0.003), x1: q(hx, 0.997), y0: q(hy, 0.003), y1: q(hy, 0.997) };
    const G = 256, cs = 65536 / G, cStart = new Int32Array(G * G + 1), cell = new Int32Array(n);
    for (let i = 0; i < n; i++) { cell[i] = Math.min(G - 1, (Y[i] / cs) | 0) * G + Math.min(G - 1, (X[i] / cs) | 0); cStart[cell[i] + 1]++; }
    for (let c = 0; c < G * G; c++) cStart[c + 1] += cStart[c];
    const cPos = cStart.slice(0, G * G), cItems = new Int32Array(n);
    for (let i = 0; i < n; i++) cItems[cPos[cell[i]]++] = i;
    DATA = { j, n, X, Y, D16, TG, act, art, nD, domCount, typeCount, frame, G, cs, cStart, cItems, bytes: buf.byteLength, loadMs: performance.now() - t0 };
    return DATA;
  })();
  return DATA_P.catch((e) => { DATA_P = null; throw e; });
}

function h(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null && v !== false) e.setAttribute(k, v === true ? "" : v);
  for (const k of kids.flat()) if (k != null && k !== false) e.append(k);
  return e;
}
const svgIcon = (kind) => {
  const i = h("i", { class: "mm-shape mm-shape-" + kind, "aria-hidden": "true" });
  i.innerHTML = kind === "word" ? '<svg viewBox="0 0 14 14"><rect x="2" y="2" width="10" height="10"/></svg>' : '<svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="5"/></svg>';
  return i;
};

export async function mountMeaningMap(el, { lang = "ar", dir, t, N, domainLabel = (id) => id, href = (id, no) => `#/act/${encodeURIComponent(id)}${no ? "#no-" + no : ""}` }) {
  dir ||= lang === "ar" ? "rtl" : "ltr";
  const Dt = await loadMeaningMap();
  const { j, n, X, Y, D16, TG, act, art, nD, domCount, typeCount, frame, G, cs, cStart, cItems } = Dt;
  const nCls = nD + 1;
  const domName = (d) => (d < nD ? domainLabel(j.domains[d]) : t.noDomain);
  const nameOf = (i) => { const a = parseActId(j.acts[act[i]]); return actName(a.type, a.number, a.year, lang); };
  const artTxt = (no) => (no ? t.art(lang === "ar" ? ltr(String(no)) : String(no)) : "");
  const big = domCount.slice(0, nD).reduce((b, c, d) => (c > domCount[b] ? d : b), 0);
  const summary = t.summary(N(n), N(nD), domName(big), N(domCount[big]), [n, nD, domCount[big]]);

  const uid = "mm" + Math.random().toString(36).slice(2, 8);
  el.replaceChildren();
  const root = h("figure", { class: "mm", dir, lang, "aria-label": t.h });
  el.append(root);
  const C = readColors();
  const canvas = h("canvas", { role: "img", "aria-label": summary });
  const view = h("div", { class: "mm-view", tabindex: "0", role: "group", "aria-label": t.viewLabel, "aria-describedby": uid + "-hint" }, canvas);
  const btn = (cls_, label, svg) => { const b = h("button", { type: "button", class: "mm-btn " + cls_, "aria-label": label, title: label }); b.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${svg}</svg>`; return b; };
  const bIn = btn("mm-in", t.zoomIn, '<path d="M12 5v14M5 12h14"/>');
  const bOut = btn("mm-out", t.zoomOut, '<path d="M5 12h14"/>');
  const bReset = btn("mm-reset", t.reset, '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="2.5"/>');
  const bFull = btn("mm-fullbtn", t.full, '<path d="M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5"/>');
  bFull.setAttribute("aria-pressed", "false");
  const ctl = h("div", { class: "mm-ctl", role: "group", "aria-label": t.controls }, bIn, bOut, bReset, bFull);
  const bClose = h("button", { type: "button", class: "mm-close", hidden: true }, t.exitFull);
  const tip = h("div", { class: "mm-tip", hidden: true });
  const stage = h("div", { class: "mm-stage" }, view, ctl, bClose, tip);
  const hint = h("p", { class: "mm-hint", id: uid + "-hint" });
  const bFit = h("button", { type: "button", class: "btn quiet small mm-fit", disabled: true }, t.fit);
  const bar = h("div", { class: "mm-bar" }, bFit);
  const domOrder = [...Array(nD).keys()].concat(domCount[nD] ? [nD] : []);
  const domBtns = new Array(nCls);
  for (const d of domOrder) {
    domBtns[d] = h("button", { type: "button", class: "mm-dom", "aria-pressed": "true", style: `--c:${C.domHex[d]}`, "data-domain": d < nD ? j.domains[d] : "none" },
      h("i", { class: "mm-sw", "aria-hidden": "true" }), h("span", {}, domName(d)), h("bdi", { class: "mm-n" }, N(domCount[d])));
  }
  const bAll = h("button", { type: "button", class: "mm-all" }, t.showAll), bNone = h("button", { type: "button", class: "mm-all" }, t.hideAll);
  const typeBtns = TYPE_GROUPS.map((g, k) => (typeCount[k] ? h("button", { type: "button", class: "mm-type", "aria-pressed": "true", "data-type": g },
    h("span", {}, t.types[g]), h("bdi", { class: "mm-n" }, N(typeCount[k]))) : null));
  const legend = h("div", { class: "mm-legend" },
    h("div", { class: "mm-lrow" }, h("h3", { class: "mm-lh", id: uid + "-ld" }, t.domainsH), h("div", { class: "mm-allrow" }, bAll, bNone)),
    h("p", { class: "mm-note", id: uid + "-ldh" }, t.domainsHint),
    h("div", { class: "mm-doms", role: "group", "aria-labelledby": uid + "-ld", "aria-describedby": uid + "-ldh" }, domOrder.map((d) => domBtns[d])),
    h("h3", { class: "mm-lh", id: uid + "-lt" }, t.typesH),
    h("div", { class: "mm-types", role: "group", "aria-labelledby": uid + "-lt" }, typeBtns.filter(Boolean)));
  const ringed = h("div", { class: "mm-ringed", "aria-labelledby": uid + "-rh", role: "region" },
    h("h3", { class: "mm-lh", id: uid + "-rh" }, t.ringedH), h("div", { class: "mm-rlists" }));
  const pct = (c) => t.pct(N(Math.round((c / n) * 1000) / 10));
  const table = h("table", { class: "mm-table" },
    h("thead", {}, h("tr", {}, t.tableHead.map((x, i) => h("th", { scope: "col", class: i ? "num" : null }, x)))),
    h("tbody", {}, domOrder.slice().sort((a, b) => domCount[b] - domCount[a]).map((d) => h("tr", {},
      h("th", { scope: "row" }, h("i", { class: "mm-sw", "aria-hidden": "true", style: `--c:${C.domHex[d]}` }), h("span", {}, domName(d))),
      h("td", { class: "num" }, N(domCount[d])), h("td", { class: "num" }, pct(domCount[d]))))),
    h("tfoot", {}, h("tr", {}, h("th", { scope: "row" }, t.total), h("td", { class: "num" }, N(n)), h("td", { class: "num" }, ""))));
  const alt = h("div", { class: "mm-alt" }, h("p", { class: "mm-sum" }, summary),
    h("details", { class: "mm-twin" }, h("summary", {}, t.tableSum), h("div", { class: "mm-scroll" }, table)));
  root.append(h("div", { class: "mm-grid" }, h("div", { class: "mm-main" }, bar, stage, hint), ringed, legend), alt);
  const ctx = canvas.getContext("2d", { alpha: false });

  function readColors() {
    const s = getComputedStyle(root), v = (name, fb) => s.getPropertyValue(name).trim() || fb;
    const surface = parseColor(v("--mm-surface", FALLBACK_SURFACE), FALLBACK_SURFACE);
    const domRGB = [];
    for (let d = 0; d < nD; d++) domRGB.push(parseColor(v(`--mm-${j.domains[d]}`, FALLBACK_NONE), FALLBACK_NONE));
    domRGB.push(parseColor(v("--mm-none", FALLBACK_NONE), FALLBACK_NONE));
    const dimRGB = domRGB.map((c) => mix(c, surface, DIM));
    return { surface: hex(surface), ink: v("--mm-ink", FALLBACK_INK), halo: hex(surface), font: s.fontFamily || "system-ui, sans-serif",
      domHex: domRGB.map(hex), dimHex: dimRGB.map(hex), u: { bg: u32(surface), dom: domRGB.map(u32), dim: dimRGB.map(u32) } };
  }

  let W = 0, H = 0, dpr = 1, fitK = 1, raf = 0;
  const FX = (frame.x0 + frame.x1) / 2, FY = (frame.y0 + frame.y1) / 2;
  const V = { x: FX, y: FY, k: 1 };
  let touched = false, full = false, returnFocus = null, lastType = "mouse", destroyed = false;
  let hoverI = -1, sel = -1, selPinned = false, hlDom = -1, hlRing = -1;
  const hidD = new Uint8Array(nCls), hidT = new Uint8Array(TYPE_GROUPS.length);
  let rings = [], ringIdx = [], ringAnim = 0, ringT0 = 0;
  const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const zfOf = (k) => Math.pow(k / fitK, 0.6);
  const rAt = (k) => Math.min(9, 0.62 * zfOf(k));
  const clampK = (k) => Math.max(fitK * 0.7, Math.min(fitK * 80, k));
  const req = () => { if (!raf && !destroyed) raf = requestAnimationFrame(draw); };
  const toScreen = (i) => [(X[i] - V.x) * V.k + W / 2, (Y[i] - V.y) * V.k + H / 2];
  const visible = (i) => !hidD[D16[i]] && !hidT[TG[i]];

  function fit() { return Math.max(1e-5, Math.min((W - 24) / (frame.x1 - frame.x0), (H - 24) / (frame.y1 - frame.y0))); }
  function resize() {
    const w = view.clientWidth, hh = view.clientHeight;
    if (!w || !hh) return;
    const old = fitK;
    W = w; H = hh; dpr = Math.min(2, window.devicePixelRatio || 1);
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    canvas.style.width = W + "px"; canvas.style.height = H + "px";
    fitK = fit();
    if (!touched) { V.k = fitK; V.x = FX; V.y = FY; } else V.k = clampK(V.k * fitK / old);
    L.key = "";
    hideTipIfTransient();
    draw();
  }

  const layer = document.createElement("canvas"), lctx = layer.getContext("2d", { alpha: false });
  let limg = null, lbuf = null, settle = 0;
  const L = { k: 0, x: 0, y: 0, w: 0, h: 0, key: "" };
  const stateKey = () => `${hlDom}|${hidD.join("")}|${hidT.join("")}|${W}x${H}@${dpr}`;
  const settleSoon = () => { clearTimeout(settle); settle = setTimeout(() => { settle = 0; L.key = ""; req(); }, 140); };

  function draw() {
    raf = 0;
    if (!W || !H || destroyed) return;
    const t0 = performance.now();
    const key = stateKey(), k = V.k, Wd = canvas.width, Hd = canvas.height;
    let s = 1, dx = 0, dy = 0;
    const place = () => {
      s = k / L.k;
      dx = (L.x - V.x) * k * dpr + Wd / 2 - L.w * dpr * s / 2;
      dy = (L.y - V.y) * k * dpr + Hd / 2 - L.h * dpr * s / 2;
    };
    if (key !== L.key || !L.k) renderLayer(key);
    else {
      place();
      const zoomed = Math.abs(s - 1) > 1e-6;
      const covers = dx <= 0.5 && dy <= 0.5 && dx + L.w * dpr * s >= Wd - 0.5 && dy + L.h * dpr * s >= Hd - 0.5;
      if (zoomed ? !(settle && s > 0.4 && s < 2.5) : !covers) renderLayer(key);
    }
    place();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    if (Math.abs(s - 1) < 1e-6) ctx.drawImage(layer, Math.round(dx), Math.round(dy));
    else { ctx.fillStyle = C.surface; ctx.fillRect(0, 0, Wd, Hd); ctx.drawImage(layer, dx, dy, L.w * dpr * s, L.h * dpr * s); }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    drawLabels();
    drawRings(performance.now());
    const f = hoverI >= 0 ? hoverI : sel >= 0 ? sel : hlRing;
    if (f >= 0 && visible(f)) focusMark(f);
    if (!root.dataset.ready) { root.dataset.ready = "1"; globalThis.__mmReady = performance.now(); }
    if (globalThis.__mmPerf) globalThis.__mmPerf.push(performance.now() - t0);
    if (ringAnim) req();
  }

  function renderLayer(key) {
    const w = W + 2 * Math.round(W * 0.35), hgt = H + 2 * Math.round(H * 0.35), wd = Math.round(w * dpr), hd = Math.round(hgt * dpr);
    if (layer.width !== wd || layer.height !== hd) { layer.width = wd; layer.height = hd; limg = lctx.createImageData(wd, hd); lbuf = new Uint32Array(limg.data.buffer); }
    Object.assign(L, { k: V.k, x: V.x, y: V.y, w, h: hgt, key });
    const k = V.k, vx = V.x, vy = V.y, hw = w / 2, hh = hgt / 2, r = rAt(k);
    const kd = k * dpr, ox = hw * dpr - vx * kd, oy = hh * dpr - vy * kd;
    lbuf.fill(C.u.bg);
    const dimAll = hlDom >= 0;
    const sz = Math.max(1, Math.round(2 * r * dpr));
    if (sz < 16) {
      const half = sz / 2, span = new Int32Array(2 * sz);
      for (let yy = 0; yy < sz; yy++) {
        const dy = yy + 0.5 - half, w = r < TINY ? half : Math.sqrt(Math.max(0, half * half - dy * dy));
        span[2 * yy] = Math.round(half - w); span[2 * yy + 1] = Math.round(half + w);
      }
      const pass = (want, cols) => {
        for (let i = 0; i < n; i++) {
          const d = D16[i];
          if (hidD[d] || hidT[TG[i]] || (want >= 0 ? d !== want : dimAll && d === hlDom)) continue;
          const bx = Math.round(X[i] * kd + ox - half), by = Math.round(Y[i] * kd + oy - half);
          if (bx + sz <= 0 || by + sz <= 0 || bx >= wd || by >= hd) continue;
          const col = cols[d];
          for (let yy = 0; yy < sz; yy++) {
            const y = by + yy; if (y < 0 || y >= hd) continue;
            let x0 = bx + span[2 * yy], x1 = bx + span[2 * yy + 1];
            if (x0 < 0) x0 = 0; if (x1 > wd) x1 = wd;
            const row = y * wd;
            for (let x = x0; x < x1; x++) lbuf[row + x] = col;
          }
        }
      };
      pass(-1, dimAll ? C.u.dim : C.u.dom);
      if (dimAll) pass(hlDom, C.u.dom);
      lctx.putImageData(limg, 0, 0);
    } else {
      lctx.putImageData(limg, 0, 0);
      lctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const mg = (r + 2) / k, wx0 = vx - hw / k - mg, wx1 = vx + hw / k + mg, wy0 = vy - hh / k - mg, wy1 = vy + hh / k + mg;
      const per = Array.from({ length: nCls }, () => []);
      for (let i = 0; i < n; i++) {
        const x = X[i], y = Y[i]; if (x < wx0 || x > wx1 || y < wy0 || y > wy1) continue;
        const d = D16[i]; if (hidD[d] || hidT[TG[i]]) continue;
        per[d].push(i);
      }
      const order = dimAll ? [...Array(nCls).keys()].filter((d) => d !== hlDom).concat([hlDom]) : [...Array(nCls).keys()];
      for (const d of order) {
        const list = per[d];
        if (!list.length) continue;
        lctx.fillStyle = dimAll && d !== hlDom ? C.dimHex[d] : C.domHex[d];
        lctx.beginPath();
        for (const i of list) { const sx = (X[i] - vx) * k + hw, sy = (Y[i] - vy) * k + hh; lctx.moveTo(sx + r, sy); lctx.arc(sx, sy, r, 0, TAU); }
        lctx.fill();
      }
      lctx.setTransform(1, 0, 0, 1, 0, 0);
    }
  }

  const labelFs = () => Math.max(11, Math.min(13, Math.min(W, H) / 46));
  let ringBoxes = [];
  function drawLabels() {
    const fs = labelFs(), lh = fs * 1.5;
    ctx.font = `600 ${fs}px ${C.font}`;
    ctx.direction = dir; ctx.textAlign = "center"; ctx.textBaseline = "middle"; ctx.lineJoin = "round";
    const placed = ringBoxes.slice();
    const free = (b) => b[0] >= 2 && b[1] >= 2 && b[2] <= W - 2 && b[3] <= H - 2 && placed.every((p) => b[0] >= p[2] || b[2] <= p[0] || b[1] >= p[3] || b[3] <= p[1]);
    const items = j.labels.map((lb) => ({ d: j.domains.indexOf(lb.domain), x: lb.x, y: 65535 - lb.y, n: lb.n })).filter((o) => o.d >= 0 && !hidD[o.d]).sort((a, b) => b.n - a.n);
    for (const o of items) {
      const ax = (o.x - V.x) * V.k + W / 2, ay = (o.y - V.y) * V.k + H / 2;
      if (ax < 4 || ax > W - 4 || ay < 4 || ay > H - 4) continue;
      const txt = domName(o.d), tw = ctx.measureText(txt).width + 8;
      let spot = null;
      for (let ring = 0; ring <= 6 && !spot; ring++) {
        const offs = ring === 0 ? [[0, 0]] : [[0, -ring], [0, ring], [ring, 0], [-ring, 0], [ring, -ring], [-ring, -ring], [ring, ring], [-ring, ring]];
        for (const [ox, oy] of offs) {
          const cx = ax + ox * tw * 0.55, cy = ay + oy * lh;
          const b = [cx - tw / 2, cy - lh / 2, cx + tw / 2, cy + lh / 2];
          if (free(b)) { spot = [cx, cy, b]; break; }
        }
      }
      if (!spot) continue;
      const [cx, cy, b] = spot;
      placed.push(b);
      const faded = hlDom >= 0 && hlDom !== o.d;
      ctx.globalAlpha = faded ? 0.35 : 1;
      if (Math.hypot(cx - ax, cy - ay) > lh * 0.8) {
        const ex = Math.max(b[0], Math.min(b[2], ax)), ey = Math.max(b[1], Math.min(b[3], ay));
        ctx.strokeStyle = C.ink; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(ax, ay); ctx.lineTo(ex, ey); ctx.stroke();
        ctx.fillStyle = C.ink; ctx.beginPath(); ctx.arc(ax, ay, 2, 0, TAU); ctx.fill();
      }
      ctx.strokeStyle = C.halo; ctx.lineWidth = 4; ctx.strokeText(txt, cx, cy);
      ctx.fillStyle = C.ink; ctx.fillText(txt, cx, cy);
      ctx.globalAlpha = 1;
    }
    ctx.direction = "ltr";
  }

  function drawRings(now) {
    ringBoxes = [];
    if (!ringIdx.length) { ringAnim = 0; return; }
    let p = 1;
    if (ringAnim) { p = Math.min(1, (now - ringT0) / 700); if (p >= 1) ringAnim = 0; }
    const R = 7;
    for (const g of ringIdx) {
      const i = g.map;
      if (!visible(i)) continue;
      const [sx, sy] = toScreen(i);
      if (sx < -20 || sx > W + 20 || sy < -20 || sy > H + 20) continue;
      ringBoxes.push([sx - R - 3, sy - R - 3, sx + R + 3, sy + R + 3]);
      if (p < 1) {
        ctx.strokeStyle = C.ink; ctx.globalAlpha = (1 - p) * 0.55; ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.arc(sx, sy, R + (1 - p) * 26, 0, TAU); ctx.stroke(); ctx.globalAlpha = 1;
      }
      ctx.fillStyle = C.domHex[D16[i]]; ctx.beginPath(); ctx.arc(sx, sy, 2.6, 0, TAU); ctx.fill();
      const shape = (w) => {
        ctx.lineWidth = w; ctx.beginPath();
        if (g.meaning != null) ctx.arc(sx, sy, R, 0, TAU);
        if (g.word != null) { ctx.moveTo(sx - R + 0.5, sy - R + 0.5); ctx.rect(sx - R + 0.5, sy - R + 0.5, 2 * R - 1, 2 * R - 1); }
        ctx.stroke();
      };
      ctx.strokeStyle = C.halo; shape(5);
      ctx.strokeStyle = C.ink; shape(2);
    }
  }
  function focusMark(i) {
    const [sx, sy] = toScreen(i), r = Math.max(2.6, rAt(V.k));
    ctx.fillStyle = C.domHex[D16[i]]; ctx.beginPath(); ctx.arc(sx, sy, r + 1, 0, TAU); ctx.fill();
    ctx.strokeStyle = C.halo; ctx.lineWidth = 5; ctx.beginPath(); ctx.arc(sx, sy, r + 5, 0, TAU); ctx.stroke();
    ctx.strokeStyle = C.ink; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(sx, sy, r + 5, 0, TAU); ctx.stroke();
  }

  function pick(sx, sy, tol) {
    if (!W) return -1;
    const k = V.k, wx = V.x + (sx - W / 2) / k, wy = V.y + (sy - H / 2) / k, r = rAt(k);
    const Rw = (r + tol + 6) / k;
    const gx0 = Math.max(0, ((wx - Rw) / cs) | 0), gx1 = Math.min(G - 1, ((wx + Rw) / cs) | 0);
    const gy0 = Math.max(0, ((wy - Rw) / cs) | 0), gy1 = Math.min(G - 1, ((wy + Rw) / cs) | 0);
    let best = -1, bs = Infinity;
    for (let gy = gy0; gy <= gy1; gy++) for (let gx = gx0; gx <= gx1; gx++) {
      const c = gy * G + gx;
      for (let q = cStart[c]; q < cStart[c + 1]; q++) {
        const i = cItems[q];
        if (!visible(i)) continue;
        const ring = ringSet.has(i), rr = ring ? 7 : r;
        const ddx = (X[i] - wx) * k, ddy = (Y[i] - wy) * k, d = Math.sqrt(ddx * ddx + ddy * ddy);
        if (d > rr + tol) continue;
        const score = d - rr - (ring ? 4 : 0);
        if (score < bs) { bs = score; best = i; }
      }
    }
    return best;
  }

  let tipI = -1, tipPinned = false;
  function showTip(i, pinned) {
    tipI = i; tipPinned = pinned;
    const d = D16[i], id = j.acts[act[i]], a = parseActId(id);
    const tl = a.ed === "ar" ? "ar" : "fr";
    tip.replaceChildren(...[
      h("p", { class: "mm-tip-dom", style: `--c:${C.domHex[d]}` }, h("i", { class: "mm-sw", "aria-hidden": "true" }), h("span", {}, domName(d))),
      h("p", { class: "mm-tip-name" }, h("bdi", {}, nameOf(i))),
      art[i] ? h("p", { class: "mm-tip-meta" }, artTxt(art[i])) : null,
      pinned ? h("p", { class: "mm-tip-act" }, h("a", { href: href(id, art[i]), hreflang: tl }, t.open)) : null,
      pinned && lastType !== "touch" ? null : h("p", { class: "mm-tip-foot" }, pinned ? t.tapAgain : t.clickOpen)].filter(Boolean));
    tip.classList.toggle("pinned", pinned);
    tip.hidden = false;
    placeTip(i);
  }
  function placeTip(i) {
    const [sx, sy] = toScreen(i);
    if (sx < 0 || sx > W || sy < 0 || sy > H) { tip.hidden = true; return; }
    const tw = tip.offsetWidth, th = tip.offsetHeight, gap = 16;
    const cx = (l) => Math.max(6, Math.min(W - tw - 6, l)), cy = (t_) => Math.max(6, Math.min(H - th - 6, t_));
    const boxes = [ctl, bClose].filter((b) => !b.hidden).map((b) => [b.offsetLeft - 4, b.offsetTop - 4, b.offsetLeft + b.offsetWidth + 4, b.offsetTop + b.offsetHeight + 4]);
    boxes.push([sx - 12, sy - 12, sx + 12, sy + 12]);
    const clear = ([l, t_]) => boxes.every(([x0, y0, x1, y1]) => l >= x1 || l + tw <= x0 || t_ >= y1 || t_ + th <= y0);
    const left = cx(sx - tw / 2);
    const tries = [[left, sy - th - gap], [left, sy + gap], [sx + gap, cy(sy - th / 2)], [sx - tw - gap, cy(sy - th / 2)]];
    const spot = tries.map(([l, t_]) => [cx(l), cy(t_)]).find(clear) || [left, cy(sy - th - gap)];
    tip.style.left = spot[0] + "px"; tip.style.top = spot[1] + "px";
  }
  function hideTip() { tip.hidden = true; tipI = -1; tipPinned = false; }
  function hideTipIfTransient() { if (tipI >= 0 && !tipPinned) hideTip(); else if (tipI >= 0) placeTip(tipI); }

  function setHover(i) { if (i !== hoverI) { hoverI = i; req(); } }
  function select(i, pinned) { sel = i; selPinned = pinned && i >= 0; if (i >= 0) showTip(i, pinned); else hideTip(); req(); }
  function go(i) { location.hash = href(j.acts[act[i]], art[i]); }

  function clampCentre() {
    const mx = (frame.x1 - frame.x0) * 0.6, my = (frame.y1 - frame.y0) * 0.6;
    V.x = Math.max(FX - mx, Math.min(FX + mx, V.x)); V.y = Math.max(FY - my, Math.min(FY + my, V.y));
  }
  function afterMove() { if (tipI >= 0) (tipPinned ? placeTip(tipI) : hideTip()); req(); }
  function zoomAt(sx, sy, f) {
    const wx = V.x + (sx - W / 2) / V.k, wy = V.y + (sy - H / 2) / V.k;
    V.k = clampK(V.k * f);
    V.x = wx - (sx - W / 2) / V.k; V.y = wy - (sy - H / 2) / V.k;
    clampCentre(); touched = true; settleSoon(); afterMove();
  }
  function reset() { V.k = fitK; V.x = FX; V.y = FY; touched = false; afterMove(); }
  function fitRings() {
    const pts = ringIdx.map((g) => g.map).filter((i) => visible(i));
    if (!pts.length) return;
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    for (const i of pts) { x0 = Math.min(x0, X[i]); x1 = Math.max(x1, X[i]); y0 = Math.min(y0, Y[i]); y1 = Math.max(y1, Y[i]); }
    const pad = 56;
    V.k = clampK(Math.min((W - 2 * pad) / Math.max(x1 - x0, 1), (H - 2 * pad) / Math.max(y1 - y0, 1), fitK * 24));
    V.x = (x0 + x1) / 2; V.y = (y0 + y1) / 2;
    touched = true; L.key = ""; afterMove();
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
    if (P.size === 1) gest = { type: "tap", x0: p.x, y0: p.y, vx: V.x, vy: V.y };
    else if (P.size === 2) {
      const [a, b] = [...P.values()], mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
      gest = { type: "pinch", d0: dist(a, b), k0: V.k, wx: V.x + (mx - W / 2) / V.k, wy: V.y + (my - H / 2) / V.k };
      hideTipIfTransient();
    }
  }
  function onMove(e) {
    const p = local(e);
    if (!P.has(e.pointerId)) { if (e.pointerType === "mouse") hover(p); return; }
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
      if (gest.type === "tap") { view.classList.add("mm-grabbing"); setHover(-1); }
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
      view.classList.remove("mm-grabbing"); gest = null;
      if (g && g.type === "tap" && e.type === "pointerup") tap(p, e.pointerType || "mouse");
    }
  }
  function tap(p, ptype) {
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
    const i = pick(p.x, p.y, 8);
    if (i >= 0) go(i);
    else if (sel >= 0) select(-1);
  }
  function hover(p) {
    const i = pick(p.x, p.y, 8);
    view.classList.toggle("mm-over", i >= 0);
    if (i === hoverI) return;
    setHover(i);
    if (i >= 0) showTip(i, false);
    else if (sel >= 0) showTip(sel, selPinned);
    else hideTip();
  }
  function onLeave(e) {
    if (e.pointerType !== "mouse" || P.size) return;
    view.classList.remove("mm-over");
    setHover(-1);
    if (sel >= 0) showTip(sel, selPinned); else hideTip();
  }
  function onWheel(e) {
    if (!(e.ctrlKey || e.metaKey || full || document.activeElement === view)) return;
    e.preventDefault();
    const dy = e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? H : 1), p = local(e);
    zoomAt(p.x, p.y, Math.exp(-dy * (e.ctrlKey ? 0.01 : 0.002)));
  }
  function onDbl(e) { if (lastType === "touch") return; e.preventDefault(); const p = local(e); if (pick(p.x, p.y, 8) < 0) zoomAt(p.x, p.y, 2); }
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
    e.preventDefault(); clampCentre(); touched = true; afterMove();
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
  bIn.addEventListener("click", () => zoomAt(W / 2, H / 2, 1.6));
  bOut.addEventListener("click", () => zoomAt(W / 2, H / 2, 1 / 1.6));
  bReset.addEventListener("click", reset);
  bFit.addEventListener("click", fitRings);
  bFull.addEventListener("click", () => (full ? exitFull() : enterFull()));
  bClose.addEventListener("click", exitFull);

  const coarse = matchMedia("(hover: none) and (pointer: coarse)");
  function setHint() { hint.textContent = coarse.matches ? (full ? t.hintFullTouch : t.hintTouch) : t.hint; }
  function enterFull() {
    if (full) return;
    full = true; returnFocus = document.activeElement;
    root.classList.add("mm-full"); document.documentElement.classList.add("mm-lock");
    bFull.setAttribute("aria-pressed", "true"); bClose.hidden = false; setHint();
    view.focus({ preventScroll: true });
  }
  function exitFull() {
    if (!full) return;
    full = false;
    root.classList.remove("mm-full"); document.documentElement.classList.remove("mm-lock");
    bFull.setAttribute("aria-pressed", "false"); bClose.hidden = true; setHint();
    const back = returnFocus && returnFocus.isConnected && returnFocus !== bClose ? returnFocus : bFull;
    back.focus({ preventScroll: true });
    returnFocus = null;
  }
  root.addEventListener("keydown", (e) => {
    if (!full) return;
    if (e.key === "Escape") { e.preventDefault(); exitFull(); return; }
    if (e.key !== "Tab") return;
    const f = [...root.querySelectorAll("button, a[href], summary, [tabindex='0']")].filter((x) => !x.disabled && x.offsetParent !== null && !x.closest("[hidden]"));
    if (!f.length) return;
    const first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });

  function afterFilter() {
    if (sel >= 0 && !visible(sel)) select(-1);
    if (hoverI >= 0 && !visible(hoverI)) setHover(-1);
    if (hlDom >= 0 && hidD[hlDom]) hlDom = -1;
    bFit.disabled = !ringIdx.some((g) => visible(g.map));
    req();
  }
  function setHl(d) { const v = d >= 0 && !hidD[d] ? d : -1; if (v !== hlDom) { hlDom = v; req(); } }
  domOrder.forEach((d) => {
    const b = domBtns[d];
    b.addEventListener("click", () => { hidD[d] = hidD[d] ? 0 : 1; b.setAttribute("aria-pressed", hidD[d] ? "false" : "true"); setHl(hidD[d] ? -1 : d); afterFilter(); });
    b.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") setHl(d); });
    b.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse" && hlDom === d) setHl(-1); });
    b.addEventListener("focus", () => { if (b.matches(":focus-visible")) setHl(d); });
    b.addEventListener("blur", () => { if (hlDom === d) setHl(-1); });
  });
  const setAll = (v) => { for (const d of domOrder) { hidD[d] = v; domBtns[d].setAttribute("aria-pressed", v ? "false" : "true"); } hlDom = -1; afterFilter(); };
  bAll.addEventListener("click", () => setAll(0));
  bNone.addEventListener("click", () => setAll(1));
  typeBtns.forEach((b, k) => b && b.addEventListener("click", () => { hidT[k] = hidT[k] ? 0 : 1; b.setAttribute("aria-pressed", hidT[k] ? "false" : "true"); afterFilter(); }));

  let ringSet = new Set();
  function setRings(items, animate = true) {
    rings = items || [];
    const by = new Map();
    for (const it of rings) {
      if (it.map == null || it.map < 0 || it.map >= n) continue;
      const g = by.get(it.map) || { map: it.map, word: null, meaning: null };
      if (it.word != null && g.word == null) g.word = it.word;
      if (it.meaning != null && g.meaning == null) g.meaning = it.meaning;
      by.set(it.map, g);
    }
    ringIdx = [...by.values()];
    ringSet = new Set(ringIdx.map((g) => g.map));
    hlRing = -1;
    renderRingList();
    bFit.disabled = !ringIdx.some((g) => visible(g.map));
    if (animate && !reduced() && ringIdx.length) { ringAnim = 1; ringT0 = performance.now(); }
    req();
  }
  function renderRingList() {
    const box = ringed.querySelector(".mm-rlists");
    const group = (kind, label) => {
      const list = rings.filter((it) => it[kind] != null).sort((a, b) => a[kind] - b[kind]);
      if (!list.length) return null;
      return h("div", { class: "mm-rgroup" },
        h("p", { class: "mm-rg-h" }, svgIcon(kind === "word" ? "word" : "meaning"), h("span", {}, label)),
        h("ol", { class: "mm-rlist" }, list.map((it) => {
          const a = parseActId(it.act_id), name = actName(a.type, a.number, a.year, lang);
          const on = it.map != null && it.map >= 0 && it.map < n;
          const both = it.word != null && it.meaning != null;
          const li = h("li", { "data-map": on ? it.map : null },
            h("span", { class: "mm-rank" }, N(it[kind])),
            h("span", { class: "mm-rbody" },
              h("a", { href: href(it.act_id, it.art_no), hreflang: a.ed === "ar" ? "ar" : "fr" }, h("bdi", {}, name), it.art_no ? h("span", { class: "mm-rart" }, " · ", artTxt(it.art_no)) : null),
              h("span", { class: "mm-rmeta" },
                t.edIn && t.edIn[a.ed] ? h("span", { class: "mm-red" }, t.edIn[a.ed]) : null,
                on ? h("span", { class: "mm-rdom", style: `--c:${C.domHex[D16[it.map]]}` }, h("i", { class: "mm-sw", "aria-hidden": "true" }), domName(D16[it.map])) : h("span", { class: "mm-roff" }, t.notOnMap),
                both ? h("span", { class: "mm-rboth" }, t.both) : null)));
          if (on) {
            const enter = () => { hlRing = it.map; req(); };
            const leave = () => { if (hlRing === it.map) { hlRing = -1; req(); } };
            li.addEventListener("pointerenter", enter); li.addEventListener("pointerleave", leave);
            li.addEventListener("focusin", enter); li.addEventListener("focusout", leave);
          }
          return li;
        })));
    };
    box.replaceChildren(...[group("meaning", t.meaningH), group("word", t.wordH)].filter(Boolean));
  }

  setHint();
  coarse.addEventListener?.("change", setHint);
  const ro = new ResizeObserver(() => resize());
  ro.observe(view);
  resize();
  if (document.fonts && document.fonts.status !== "loaded") document.fonts.ready.then(() => req());
  const onHash = () => { if (!root.isConnected) api.destroy(); };
  addEventListener("hashchange", onHash);

  const api = {
    setRings,
    destroy() {
      if (destroyed) return;
      destroyed = true;
      ro.disconnect(); coarse.removeEventListener?.("change", setHint); removeEventListener("hashchange", onHash);
      if (raf) cancelAnimationFrame(raf);
      clearTimeout(settle);
      document.documentElement.classList.remove("mm-lock");
      root.remove();
    },
  };
  return api;
}
