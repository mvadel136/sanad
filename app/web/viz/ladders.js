import { el, fmtNum, strings, reducedMotion, onceInView, figure, tableView } from "./lib.js";

export function renderLadder(container, rows, { lang = "ar", t, title, def, note, unit = "", headK, headV, max, still = false } = {}) {
  const S = strings(lang, t);
  const { fig, plot, cap } = figure(container, { title, def, note, cls: "viz-ladder" });
  const mx = max || Math.max(...rows.map((r) => r.value), 1);
  const list = el("div", { role: "list" }, plot);
  rows.forEach((r, i) => {
    const row = el("div", { class: "lrow", role: "listitem" }, list);
    el("span", { class: "lk" }, row, r.label);
    const bar = el("span", { class: "lbar" }, row);
    el("i", { style: `--p:${Math.max(0.003, r.value / mx).toFixed(4)};--d:${(i * 0.07).toFixed(2)}s`, "aria-hidden": "true" }, bar);
    el("b", {}, bar, typeof unit === "function" ? unit(fmtNum(r.value, lang)) : `${fmtNum(r.value, lang)}${unit ? " " + unit : ""}`);
  });
  if (!reducedMotion() && !still) { fig.classList.add("anim"); onceInView(list, () => requestAnimationFrame(() => fig.classList.add("go")), 0.3); }
  if (headK) tableView(fig, S.table, [headK, headV || S.count], rows.map((r) => [r.label, fmtNum(r.value, lang)]));
  fig.appendChild(cap);
  return { destroy() {} };
}

export function renderCitedLadder(container, data, { lang = "ar", t, still = false } = {}) {
  const S = strings(lang, t), L = S.ladder;
  return renderLadder(container, data.at_least.map((r) => ({ label: L.atLeast(r.n), value: r.texts })),
    { lang, t, still, title: L.citedTitle, def: L.citedDef(fmtNum(data.texts, lang)), unit: L.textsN || L.texts, headK: S.text, headV: S.count });
}

export function renderArticlesChanged(container, data, { lang = "ar", t, still = false } = {}) {
  const S = strings(lang, t), L = S.ladder, last = Math.max(...data.by_times.map((r) => r.times));
  return renderLadder(container, data.by_times.map((r) => ({ label: L.times(r.times, r.times === last), value: r.articles })),
    { lang, t, still, title: L.artTitle, def: L.artDef, unit: L.articlesN || L.articles, headK: S.count, headV: L.articles });
}
