import { STRINGS } from "./strings.js";
import { actNo } from "../fmt.js";

export const SVGNS = "http://www.w3.org/2000/svg";

export function strings(lang, t) {
  const base = STRINGS[lang] || STRINGS.ar;
  return t ? deepMerge(base, t) : base;
}
function deepMerge(a, b) {
  const o = { ...a };
  for (const k of Object.keys(b || {})) o[k] = b[k] && typeof b[k] === "object" && !Array.isArray(b[k]) && typeof a[k] === "object" ? deepMerge(a[k], b[k]) : b[k];
  return o;
}

export function fmtNum(n, lang) {
  return new Intl.NumberFormat(lang === "en" ? "en-GB" : "fr-FR").format(n);
}
export function fmtCompact(n, lang) {
  if (Math.abs(n) < 10000) return fmtNum(n, lang);
  return fmtNum(Math.round(n / 1000), lang) + (lang === "ar" ? " ألف" : lang === "fr" ? " k" : "K");
}
export function fmtDate(iso, lang) {
  if (!iso) return "";
  const [y, m, d] = iso.split("-").map(Number);
  if (!m) return String(y);
  const M = STRINGS[lang]?.months || STRINGS.en.months;
  return `${d} ${M[m - 1]} ${y}`;
}
export function actName(type, number, year, S) {
  return `${S.types[type] || type} \u2066${actNo(number, year)}\u2069`;
}
export function parseActId(id) {
  const [base, at = ""] = String(id).split("@");
  const [edition, type, ny] = base.split(":");
  const [number, year] = (ny || "").split("-");
  return { edition, type, number, year, at: at.slice(0, 10) || null };
}

export const reducedMotion = () => matchMedia("(prefers-reduced-motion: reduce)").matches;

export function el(tag, attrs = {}, parent = null, text = null) {
  const svg = tag === "svg" || (parent && parent.namespaceURI === SVGNS);
  const n = svg ? document.createElementNS(SVGNS, tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null && v !== false) n.setAttribute(k, v === true ? "" : v);
  if (text !== null) n.textContent = text;
  if (svg && tag === "text" && text && /[\u0600-\u06FF]/.test(text)) {
    n.setAttribute("direction", "rtl"); n.style.direction = "rtl";
    const a = n.getAttribute("text-anchor") || "start";
    if (a !== "middle") n.setAttribute("text-anchor", a === "start" ? "end" : "start");
  }
  if (parent) parent.appendChild(n);
  return n;
}

export function onceInView(node, fn, threshold = 0.25) {
  if (!("IntersectionObserver" in window)) return fn();
  const io = new IntersectionObserver((es) => {
    if (es.some((e) => e.isIntersecting)) { io.disconnect(); fn(); }
  }, { threshold });
  io.observe(node);
  return () => io.disconnect();
}

export function tooltip(host) {
  host.classList.add("viz-host");
  const tip = el("div", { class: "viz-tip", role: "presentation", "aria-hidden": "true" }, host);
  return {
    show(x, y, head, rows = [], foot = "") {
      tip.replaceChildren();
      if (head) el("div", { class: "viz-tip-head" }, tip, head);
      for (const r of rows) {
        const row = el("div", { class: "viz-tip-row" }, tip);
        if (r.key) el("i", { style: `background:${r.key}`, class: r.shape ? `k-${r.shape}` : "" }, row);
        el("b", {}, row, r.value);
        if (r.label) el("span", {}, row, r.label);
      }
      if (foot) el("div", { class: "viz-tip-foot" }, tip, foot);
      tip.classList.add("on");
      const hw = host.clientWidth, tw = tip.offsetWidth, th = tip.offsetHeight;
      let left = x + 14, top = y - th - 12;
      if (left + tw > hw - 4) left = Math.max(4, x - tw - 14);
      if (top < 4) top = y + 18;
      tip.style.insetInlineStart = "auto";
      tip.style.left = left + "px"; tip.style.top = top + "px";
    },
    hide() { tip.classList.remove("on"); },
  };
}
export function rel(host, ev) {
  const r = host.getBoundingClientRect();
  return [ev.clientX - r.left, ev.clientY - r.top];
}
export function relCenter(host, node) {
  const r = host.getBoundingClientRect(), b = node.getBoundingClientRect();
  return [b.left - r.left + b.width / 2, b.top - r.top];
}

export function tableView(parent, summary, head, rows, caption = "") {
  const d = el("details", { class: "viz-table" }, parent);
  el("summary", {}, d, summary);
  const tb = el("table", {}, d);
  if (caption) el("caption", {}, tb, caption);
  const tr = el("tr", {}, el("thead", {}, tb));
  head.forEach((h, i) => el("th", { scope: "col", class: i ? "num" : null }, tr, h));
  const body = el("tbody", {}, tb);
  for (const r of rows) {
    const row = el("tr", {}, body);
    r.forEach((c, i) => {
      const td = el("td", { class: i ? "num" : null }, row);
      if (c && typeof c === "object") { if (c.href) el("a", { href: c.href }, td, c.text); else td.textContent = c.text; }
      else td.textContent = c ?? "";
    });
  }
  return d;
}

export function niceTicks(max, count = 4) {
  const raw = max / count, p = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * p).find((s) => s >= raw) || p * 10;
  const top = Math.ceil(max / step) * step;
  const t = []; for (let v = 0; v <= top + 1e-9; v += step) t.push(Math.round(v));
  return { ticks: t, top };
}

export function cssVar(node, name, fallback = "") {
  return getComputedStyle(node).getPropertyValue(name).trim() || fallback;
}

export function figure(container, { title, def, note, cls = "" }) {
  container.replaceChildren();
  const fig = el("figure", { class: `viz ${cls}` }, container);
  if (title) el("h3", { class: "viz-title" }, fig, title);
  if (def) el("p", { class: "viz-def" }, fig, def);
  const plot = el("div", { class: "viz-plot" }, fig);
  const cap = el("figcaption", { class: "viz-note" }, fig);
  if (note) cap.textContent = note;
  return { fig, plot, cap };
}

export const ease = (t) => 1 - Math.pow(1 - t, 3);
export function animate(ms, step, done) {
  if (reducedMotion() || ms <= 0) { step(1); done && done(); return () => {}; }
  let raf, t0;
  const f = (now) => {
    t0 ??= now;
    const p = Math.min(1, (now - t0) / ms);
    step(ease(p), p);
    if (p < 1) raf = requestAnimationFrame(f); else done && done();
  };
  raf = requestAnimationFrame(f);
  return () => cancelAnimationFrame(raf);
}
