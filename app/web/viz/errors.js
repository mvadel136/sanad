import { el, fmtNum, strings, reducedMotion, onceInView, tableView } from "./lib.js";
import { renderLadder } from "./ladders.js";
import { renderColumns } from "./lawOverTime.js";

const GROUPS = [
  { k: "same_act_different_date", c: "var(--viz-s1)" },
  { k: "same_number_different_acts", c: "var(--viz-s2)" },
  { k: "same_article_different_amount", c: "var(--viz-s4)" },
  { k: "same_sentence_words_digits_differ", c: "var(--viz-o3)" },
  { k: "unsure", c: "var(--viz-s3)" },
  { k: "rejected", cls: "hollow" },
  { k: "unclear", cls: "hatch" },
];

export function renderErrors(container, data, { lang = "ar", t } = {}) {
  const S = strings(lang, t), E = S.err, F = data.findings;
  const counts = { ...F.kinds, rejected: F.rejected, unclear: F.unclear };
  container.replaceChildren();
  const fig = el("figure", { class: "viz viz-err" }, container);
  el("h3", { class: "viz-title" }, fig, E.title);
  el("p", { class: "viz-def" }, fig, E.def);
  el("p", { class: "viz-err-head" }, fig, E.confirmed(fmtNum(F.confirmed, lang), fmtNum(F.checked, lang)));
  const units = el("div", { class: "units", role: "list" }, fig);
  const squares = [];
  for (const g of GROUPS) {
    const n = counts[g.k] || 0; if (!n) continue;
    if (g.k === "rejected") el("div", { class: "divider", "aria-hidden": "true" }, units);
    const [lbl, def] = E.groups[g.k];
    const box = el("div", { class: `grp ${g.cls || ""}`, role: "listitem", "aria-label": `${fmtNum(n, lang)} ${lbl}. ${def}` }, units);
    const cols = Math.max(4, Math.ceil(Math.sqrt(n * 1.5)));
    const sq = el("div", { class: "sq", style: `--cols:${cols};${g.c ? `--c:${g.c}` : ""}`, "aria-hidden": "true" }, box);
    for (let i = 0; i < n; i++) squares.push(el("i", {}, sq));
    el("span", { class: "n" }, box, fmtNum(n, lang));
    el("span", { class: "l" }, box, lbl);
    el("span", { class: "d" }, box, def);
  }
  tableView(fig, S.table, [S.text, S.count], GROUPS.filter((g) => counts[g.k]).map((g) => [E.groups[g.k][0], fmtNum(counts[g.k], lang)]));

  if (!reducedMotion()) {
    const pileFrom = () => {
      const R = units.getBoundingClientRect(), rtl = getComputedStyle(units).direction === "rtl", pc = Math.max(10, Math.floor(Math.min(R.width, 320) / 12));
      squares.forEach((s) => { s.style.transition = "none"; s.style.transform = ""; });
      const boxes = squares.map((s) => s.getBoundingClientRect());
      squares.forEach((s, i) => {
        const b = boxes[i];
        const px = rtl ? R.right - ((i % pc) + 1) * 12 : R.left + (i % pc) * 12, py = R.top + Math.floor(i / pc) * 12;
        s.style.transition = "none";
        s.style.transform = `translate(${px - b.left}px, ${py - b.top}px)`;
        s.style.filter = "grayscale(1) opacity(.55)";
      });
    };
    pileFrom();
    onceInView(units, () => {
      pileFrom();
      requestAnimationFrame(() => requestAnimationFrame(() => squares.forEach((s, i) => {
        s.style.transition = `transform .8s cubic-bezier(.2,.75,.25,1) ${(i * 3).toFixed(0)}ms, filter .5s ease ${(300 + i * 3).toFixed(0)}ms`;
        s.style.transform = ""; s.style.filter = "";
      })));
    }, 0.3);
  }

  const D = data.detail;
  if (D) {
    const sub = el("div", { class: "sub" }, fig);
    const a = el("div", {}, sub), b = el("div", {}, sub);
    const parts = Object.entries(D.date_part).sort((x, y) => y[1] - x[1]);
    renderLadder(a, parts.map(([k, v]) => ({ label: E.part[k] || k, value: v })), { lang, t, still: true, title: E.partTitle, headK: E.partTitle, headV: S.count });
    const yc = new Map(D.by_year.map((r) => [r.year, r.cases])), y0 = Math.min(...(D.y0 ? [D.y0] : []), ...yc.keys()), rowsY = [];
    for (let y = y0; y <= (D.y1 || Math.max(...yc.keys())); y++) rowsY.push({ year: y, cases: yc.get(y) || 0 });
    renderColumns(b, rowsY, { lang, t, key: "year", series: ["cases"], labels: { cases: E.cases("").trim() || S.count },
      title: E.yearTitle, def: E.yearDef, keyHead: S.year, height: 170, still: true, xLabel: (y) => String(y), xTick: (y) => (y % 10 === 0 ? String(y) : ""), legend: false });
  }
  return { destroy() {} };
}
