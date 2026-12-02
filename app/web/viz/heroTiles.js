import { el, fmtNum, strings, onceInView, reducedMotion, ease } from "./lib.js";

export function renderHeroTiles(container, data, { lang = "ar", t, page = "home", tiles } = {}) {
  const S = strings(lang, t), H = S.hero, st = data.stats, x = data.extra || {};
  const T = st.totals, years = st.pages_by_year;
  const cov = x.coverage || st.coverage;
  const missing = cov ? (cov.fr.missing.length + cov.ar.missing.length) : null;
  const expected = cov ? cov.fr.expected + cov.ar.expected : null;
  const cited = x.cited || st.cited;
  const cited10 = cited ? (cited.at_least.find((r) => r.n === 10) || {}).texts : null;
  const all = {
    articles: { v: T.articles },
    texts: { v: T.texts_merged, href: "#/texts" },
    cited10: { v: cited10, href: "#/explore" },
    changed: { v: st.life && st.life.articles_changed },
    errors: { v: st.findings && st.findings.confirmed, href: "#/errors" },
    missing: { v: missing, mark: "var(--viz-missing)", defArg: expected != null ? fmtNum(expected, lang) : "" },
  };
  const keys = (tiles || ["articles", "texts", "cited10", "changed", "errors", "missing"]).filter((k) => all[k] && all[k].v != null);

  container.replaceChildren();
  const PAGES = T.gazette_pages ?? T.pages;
  const root = el("section", { class: "viz viz-hero", "aria-label": `${fmtNum(PAGES, lang)} ${H.label}` }, container);
  const main = el("div", { class: "viz-hero-main" }, root);
  const num = el("div", { class: "viz-hero-num", "aria-hidden": "true" }, main, fmtNum(PAGES, lang));
  el("span", { class: "sr" , style: "position:absolute;inline-size:1px;block-size:1px;overflow:hidden;clip-path:inset(50%)" }, main, `${fmtNum(PAGES, lang)} ${H.label}`);
  el("div", { class: "viz-hero-lbl", "aria-hidden": "true" }, main, H.label);
  el("p", { class: "viz-hero-def" }, main, H.def);

  const rib = el("div", { class: "viz-ribbon", "aria-hidden": "true" }, main);
  const W = 680, Hh = 46, n = years.length, bw = W / n;
  const tot = years.map((r) => (r.fr || 0) + (r.ar || 0)), mx = Math.max(...tot);
  const svg = el("svg", { viewBox: `0 0 ${W} ${Hh}`, preserveAspectRatio: "none", style: "display:block;inline-size:100%;block-size:46px" }, rib);
  const cols = years.map((r, i) => {
    const h = Math.max(1, (tot[i] / mx) * (Hh - 2));
    return el("rect", { x: (i * bw + 0.6).toFixed(2), y: (Hh - h).toFixed(2), width: (bw - 1.2).toFixed(2), height: h.toFixed(2), rx: 1.2, fill: "var(--viz-s1)" }, svg);
  });
  const yr = el("div", { class: "yr" }, rib);
  el("span", {}, yr, String(years[0].year));
  const yNow = el("b", {}, yr, "");
  el("span", {}, yr, String(years[n - 1].year));

  const grid = el("div", { class: "viz-tiles" }, root);
  const tileNums = [];
  for (const k of keys) {
    const [lbl, def] = H.tiles[k];
    const tile = el("div", { class: "viz-tile" }, grid);
    const wrap = all[k].href ? el("a", { href: all[k].href }, tile) : tile;
    const b = el("b", {}, wrap, fmtNum(all[k].v, lang));
    const l = el("span", { class: "t-lbl" }, wrap);
    if (all[k].mark) el("i", { class: "t-mark", style: `background:${all[k].mark}`, "aria-hidden": "true" }, l);
    l.append(lbl);
    el("span", { class: "t-def" }, wrap, typeof def === "function" ? def(all[k].defArg) : def);
    tileNums.push([b, all[k].v]);
  }

  const key = `sanad:countup:${page}`;
  const done = (() => { try { return sessionStorage.getItem(key); } catch { return null; } })();
  if (reducedMotion() || done) return { destroy() {} };

  const cum = []; tot.reduce((a, v, i) => (cum[i] = a + v), 0);
  const frame = (p) => {
    const f = p * n, i = Math.min(n - 1, Math.floor(f));
    const v = i > 0 ? cum[i - 1] + (cum[i] - cum[i - 1]) * (f - i) : tot[0] * f;
    num.textContent = fmtNum(Math.round(p >= 1 ? PAGES : v * PAGES / (cum[n - 1] || 1)), lang);
    cols.forEach((c, j) => c.setAttribute("opacity", j <= i ? 1 : 0.12));
    yNow.textContent = p >= 1 ? "" : String(years[i].year);
  };
  let raf;
  const run = () => {
    try { sessionStorage.setItem(key, "1"); } catch {}
    frame(0);
    let t0;
    const step = (now) => {
      t0 ??= now;
      const p = Math.min(1, (now - t0) / 1800);
      frame(p < 1 ? 0.15 * p + 0.85 * ease(p) : 1);
      if (p < 1) raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
  };
  const stop = onceInView(main, run, 0);
  return { destroy() { stop && stop(); cancelAnimationFrame(raf); }, frame };
}
