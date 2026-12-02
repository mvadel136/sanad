import { esc, ltr, issueOf, edLang, isAr, frFix } from "./fmt.js";
import { S, F, N, I, D, AN, api, actHref, pageHref, crumbs, pageHead, errorBox, placeholder, lawHTML } from "./core.js";
import { HOW } from "./viz/howStrings.js";

const URL_TRACE = new URL("./data/ai-trace.json", import.meta.url).href;
const URL_BIN = new URL("./data/meaning-map.bin", import.meta.url).href;
const URL_JSON = new URL("./data/meaning-map.json", import.meta.url).href;
const FUSION_RULE = "reciprocal-rank fusion of the word and meaning rankings; general rules before individual measures; laws before decrees";
let TRACE = null;

function css() {
  const href = "viz/how.css";
  let l = document.querySelector(`link[rel="stylesheet"][href="${href}"]`);
  if (l && l.sheet) return Promise.resolve();
  if (!l) { l = document.createElement("link"); l.rel = "stylesheet"; l.href = href; document.head.append(l); }
  return new Promise((ok) => { l.addEventListener("load", ok, { once: true }); l.addEventListener("error", ok, { once: true }); setTimeout(ok, 3000); });
}
async function trace() {
  if (!TRACE) TRACE = await api(URL_TRACE);
  return TRACE;
}

const H = () => HOW[S.lang] || HOW.en;
const dec = (v, d) => { const s = new Intl.NumberFormat(S.lang === "en" ? "en-GB" : "fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d }).format(v); return S.lang === "ar" ? ltr(s) : s; };
const numIn = (s, re) => { const m = re.exec(String(s || "")); return m ? +m[1].replace(/[^\d.]/g, "") : null; };
const parseId = (id) => { const [base, at = ""] = String(id || "").split("@"); const m = /^(ar|fr):([^:]+):(.+)-([^-]+)$/.exec(base); return m ? { ed: m[1], type: m[2], number: m[3], year: /^\d{4}$/.test(m[4]) ? m[4] : null, at: at.slice(0, 10) || null } : { ed: "", type: "", number: String(id || ""), year: null, at: null }; };
const nameOf = (id) => { const a = parseId(id); return AN(a.type, a.number, a.year) + (a.at ? ` (${a.at})` : ""); };
const edTag = (id) => { const e = parseId(id).ed; return e && S.T.edIn && S.T.edIn[e] ? ` <span class="how-ed">${esc(S.T.edIn[e])}</span>` : ""; };
const actLink = (id, ed = true) => `<a href="${esc(actHref(id))}" hreflang="${parseId(id).ed === "ar" ? "ar" : "fr"}"><bdi>${esc(nameOf(id))}</bdi></a>${ed ? edTag(id) : ""}`;
const artHref = (id, no) => `${actHref(id)}${no ? "#no-" + no : ""}`;
const artLink = (id, no) => (no ? `<a href="${esc(artHref(id, no))}" hreflang="${parseId(id).ed === "ar" ? "ar" : "fr"}">${esc(H().art(I(no)))}</a>` : "");
const tokLang = (s) => (isAr(s) ? 'lang="ar" dir="rtl"' : 'lang="fr" dir="ltr"');
const fx = (html) => F(html);

export async function renderHow(main, q) {
  main.innerHTML = placeholder(6);
  let tr;
  try { [tr] = await Promise.all([trace(), css()]); } catch (e) { return errorBox(main, () => renderHow(main, q), e); }
  const h = H(), t = S.T, list = tr.traces || [];
  if (!list.length) return errorBox(main, () => renderHow(main, q));
  let cur = Math.max(0, Math.min(list.length - 1, parseInt(q && q.get("q"), 10) || 0));
  const c = tr.corpus || {};
  const cLabel = (v, raw) => (typeof v === "function" ? v(raw) : v);
  const corpus = [["pages", c.pages], ["acts", c.acts], ["articles", c.articles], ["vectors", c.vectors], ["graph", c.graph_texts]].filter(([, v]) => v != null);
  const head = pageHead(`${crumbs([[t.crumbHome, "#/"], [t.nav.explore, "#/explore"], [h.title, ""]])}
      <h1>${esc(F(h.title))}</h1><p class="lede">${esc(F(h.lede))}</p>`,
    `<h2 class="ph-h">${esc(F(h.corpusH))}</h2><ul class="how-corpus">${corpus.map(([k, v]) => `<li><b>${esc(N(v))}</b> <span>${esc(F(cLabel(h.corpus[k], v)))}</span></li>`).join("")}</ul>`, "how-head");
  const qBtn = (x, i) => `<button type="button" class="how-qbtn" data-q="${i}" aria-pressed="${i === cur}" lang="${x.lang === "ar" ? "ar" : "fr"}" dir="${x.lang === "ar" ? "rtl" : "ltr"}">
      <span class="how-qn" aria-hidden="true">${esc(N(i + 1))}</span><span class="how-qt">${x.lang === "ar" ? esc(x.question) : frFix(esc(x.question))}</span></button>`;
  main.innerHTML = `<div class="how" data-q="${cur}">${head}
    <section class="band how-pick" aria-labelledby="how-pick-h"><div class="wrap">
      <h2 id="how-pick-h">${esc(F(h.pickH))}</h2><p class="intro">${fx(esc(h.pickP(N(list.length))))}</p>
      <div class="how-qs" role="group" aria-label="${esc(F(h.pickLabel))}">${list.map(qBtn).join("")}</div>
    </div></section>
    <section class="band how-run" aria-labelledby="how-steps-h"><div class="wrap">
      <h2 id="how-steps-h">${esc(F(h.stepsH))}</h2>
      <p class="sr" role="status" aria-live="polite" id="how-live"></p>
      <ol class="how-steps" id="how-steps">${stepsHTML(list[cur])}</ol>
    </div></section>
    <section class="band tint how-map" id="how-map" aria-labelledby="how-map-h"><div class="wrap">
      <h2 id="how-map-h">${esc(F(h.map.h))}</h2>
      <p class="intro">${fx(esc(h.map.intro(N(c.vectors), c.vectors)))}</p>
      <p class="how-ringnote"><span class="how-shapes" aria-hidden="true"><svg viewBox="0 0 14 14"><circle cx="7" cy="7" r="5"/></svg><svg viewBox="0 0 14 14"><rect x="2" y="2" width="10" height="10"/></svg></span><span>${fx(esc(h.map.rings))}</span></p>
      <p class="how-method small" id="how-method" hidden></p>
      <div class="how-mapbox" id="how-mapbox"></div>
    </div></section>
    <section class="band how-close"><div class="wrap"><p>${fx(esc(h.closing))}</p>
      <p class="next-links"><a class="go" href="#/method">${esc(F(h.closingLink))}</a><a class="go" href="#/ask">${esc(F(h.askLink))}</a></p></div></section>
  </div>`;
  const root = main.querySelector(".how");
  const live = root.querySelector("#how-live");

  let map = null;
  const ringsOf = (x) => {
    const st = Object.fromEntries((x.steps || []).map((s) => [s.step, s]));
    const items = [];
    (st.word_search?.top || []).forEach((a, k) => items.push({ map: a.map, act_id: a.act_id, art_no: a.art_no, word: k + 1, meaning: null }));
    (st.meaning_search?.top || []).forEach((a, k) => items.push({ map: a.map, act_id: a.act_id, art_no: a.art_no, word: null, meaning: k + 1 }));
    return items;
  };
  root.querySelector(".how-qs").addEventListener("click", (e) => {
    const b = e.target.closest(".how-qbtn");
    if (!b) return;
    const i = +b.dataset.q;
    if (i === cur) return;
    cur = i;
    for (const x of root.querySelectorAll(".how-qbtn")) x.setAttribute("aria-pressed", String(+x.dataset.q === cur));
    root.dataset.q = String(cur);
    history.replaceState(history.state, "", `#/how?q=${cur}`);
    root.querySelector("#how-steps").innerHTML = stepsHTML(list[cur]);
    live.textContent = F(h.stepsFor(list[cur].question));
    if (map) map.setRings(ringsOf(list[cur]), true);
  });
  root.dataset.ready = "1";

  const box = root.querySelector("#how-mapbox");
  const small = matchMedia("(pointer: coarse)").matches || matchMedia("(max-width: 39.99rem)").matches;
  let loading = false;
  async function loadMap() {
    if (loading || map) return;
    loading = true;
    box.innerHTML = `<p class="how-maploading" role="status">${esc(F(h.map.loading))}</p>`;
    try {
      globalThis.__mmT0 = performance.now();
      const [mod, cats] = await Promise.all([import("./viz/meaningMap.js"), api("/api/categories").catch(() => null)]);
      const lab = {};
      for (const d of (cats && cats.domains) || []) lab[d.id] = (d.label && (d.label[S.lang] || d.label.en)) || d.id;
      const data = await mod.loadMeaningMap();
      if (!box.isConnected) return;
      const m = data.j.method || "";
      const dims = numIn(m, /\(([\d,]+) dims\)/), pca = numIn(m, /PCA (\d+) dims/), pct = numIn(m, /\((\d+)% of variance\)/);
      const note = root.querySelector("#how-method");
      if (dims && pca && pct != null) { note.textContent = F(`${h.map.methodModel} ${h.map.method(N(dims), N(pca), h.map.pct(N(pct)), pca)}`); note.hidden = false; }
      map = await mod.mountMeaningMap(box, { lang: S.lang, dir: S.T.dir, t: { ...h.map, art: h.art, both: h.both, notOnMap: h.notOnMap, edIn: S.T.edIn || {} }, N, domainLabel: (id) => lab[id] || id, href: artHref });
      map.setRings(ringsOf(list[cur]), false);
      globalThis.__mmMountMs = performance.now() - globalThis.__mmT0;
    } catch (e) {
      console.warn("how: meaning map", e);
      if (!box.isConnected) return;
      box.innerHTML = `<p class="how-mapfail" role="alert">${esc(F(h.map.failed))}</p><p><button type="button" class="btn quiet small" data-retry>${esc(F(h.map.retry))}</button></p>`;
      box.querySelector("[data-retry]").onclick = () => loadMap();
    } finally { loading = false; }
  }
  if (small) {
    box.innerHTML = `<div class="how-gate"><p class="small">${fx(esc(h.map.gateNote))}</p><button type="button" class="btn how-gatebtn">${esc(F(h.map.gateNoSize))}</button></div>`;
    const gb = box.querySelector(".how-gatebtn");
    gb.addEventListener("click", () => loadMap().then(() => { const v = box.querySelector(".mm-view"); if (v) v.focus({ preventScroll: true }); }));
    Promise.all([URL_BIN, URL_JSON].map((u) => fetch(u, { method: "HEAD" }).then((r) => +r.headers.get("content-length") || 0)))
      .then(([a, b]) => { if (a && b && gb.isConnected) gb.textContent = F(h.map.gate(N(Math.round((a + b) / 1e5) / 10))); }).catch(() => {});
  } else if ("IntersectionObserver" in window) {
    const io = new IntersectionObserver((es) => { if (es.some((x) => x.isIntersecting)) { io.disconnect(); loadMap(); } }, { rootMargin: "600px 0px" });
    io.observe(root.querySelector(".how-map"));
  } else loadMap();
}

function stepsHTML(x) {
  const h = H(), st = Object.fromEntries((x.steps || []).map((s) => [s.step, s]));
  const total = x.total_ms || 0;
  const time = (ms) => {
    if (ms == null) return "";
    const w = total ? Math.max(0.5, Math.min(100, (ms / total) * 100)) : 0;
    return `<p class="how-time"><span class="sr">${esc(F(h.timeLabel))}: </span><b>${esc(h.ms(N(ms)))}</b><span class="how-tbar" aria-hidden="true"><i style="inline-size:${w.toFixed(1)}%"></i></span></p>`;
  };
  const step = (key, title, body, out, ms) => `<li class="how-step" data-step="${key}"><span class="how-mark" aria-hidden="true"></span><h3 class="how-h">${esc(F(title))}</h3>
      <div class="how-body">${body ? `<p class="how-p">${fx(body)}</p>` : ""}<div class="how-out">${out}</div>${time(ms)}</div></li>`;
  const S_ = h.step, out = [];
  const qLang = x.lang === "ar" ? "ar" : "fr";
  out.push(step("question", S_.question.h, esc(S_.question.p),
    `<p class="how-qtext" lang="${qLang}" dir="${qLang === "ar" ? "rtl" : "ltr"}">${qLang === "ar" ? esc(x.question) : frFix(esc(x.question))}</p>
     <p class="how-meta">${esc(h.langName[qLang])}${total ? ` · ${fx(esc(S_.question.total(N(total))))}` : ""}</p>`, null));
  const w = st.words || {};
  const chips = (arr) => `<ul class="how-toks">${arr.map((s) => `<li class="how-tok" ${tokLang(s)}>${esc(s)}</li>`).join("")}</ul>`;
  out.push(step("words", S_.words.h, esc(S_.words.p),
    `<div class="how-kv"><p class="how-k">${esc(F(S_.words.kept))}</p>${(w.tokens || []).length ? chips(w.tokens) : ""}</div>
     <div class="how-kv"><p class="how-k">${esc(F(S_.words.added))}</p>${(w.translations || []).length ? chips(w.translations) : `<p class="how-none">${esc(F(S_.words.none))}</p>`}</div>`, w.ms));
  const ws = st.word_search || {}, ms_ = st.meaning_search || {};
  const wRow = new Set((ws.top || []).map((a) => a.rowid)), mRow = new Set((ms_.top || []).map((a) => a.rowid));
  const table = (top, scoreKey, scoreHead, fmt, width, other, cap) => `<div class="how-scroll"><table class="how-hits">
      <caption>${fx(esc(cap))}</caption>
      <thead><tr><th scope="col" class="num">${esc(h.cols.rank)}</th><th scope="col">${esc(h.cols.text)}</th><th scope="col" class="num">${esc(scoreHead)}</th></tr></thead>
      <tbody>${top.map((a, k) => `<tr><td class="num">${esc(N(k + 1))}</td><td><span class="how-hit">${actLink(a.act_id, false)}<span class="how-sep" aria-hidden="true"> · </span>${artLink(a.act_id, a.art_no)}</span>
        <span class="how-hitm">${edTag(a.act_id)}${other.has(a.rowid) ? ` <span class="how-both">${esc(F(h.both))}</span>` : ""}</span></td>
        <td class="num"><span class="how-sc"><span>${esc(fmt(a[scoreKey]))}</span><span class="how-bar" aria-hidden="true"><i style="inline-size:${width(a[scoreKey]).toFixed(1)}%"></i></span></span></td></tr>`).join("")}</tbody></table></div>`;
  const nArt = numIn(ws.index, /over ([\d,]+) articles/);
  const wTop = ws.top || [], bmMax = Math.max(...wTop.map((a) => a.bm25 || 0), 1e-9);
  out.push(step("word_search", S_.word_search.h, esc(nArt ? S_.word_search.p(N(nArt), nArt) : S_.word_search.pNoCount),
    wTop.length ? table(wTop, "bm25", S_.word_search.score, (v) => dec(v, 1), (v) => (v / bmMax) * 100, mRow, S_.word_search.caption(N(wTop.length))) : "", ws.ms));
  const dims = numIn(ms_.model, /([\d,]+) dimensions/), pairs = numIn(ms_.model, /on ([\d,]+) question-article pairs/);
  const mTop = ms_.top || [];
  out.push(step("meaning_search", S_.meaning_search.h, esc(dims ? S_.meaning_search.p(N(dims), dims) : S_.meaning_search.pNoCount),
    (pairs && /BGE-M3/.test(ms_.model || "") ? `<p class="how-meta">${fx(esc(S_.meaning_search.model(N(pairs), pairs)))}</p>` : "") +
    (mTop.length ? table(mTop, "cosine", S_.meaning_search.score, (v) => dec(v, 3), (v) => Math.max(0, Math.min(1, v)) * 100, wRow, S_.meaning_search.caption(N(mTop.length))) : ""), ms_.ms));
  const fu = st.fusion || {};
  out.push(step("fusion", S_.fusion.h, !fu.rule || fu.rule === FUSION_RULE ? esc(S_.fusion.p) : "",
    (fu.rule && fu.rule !== FUSION_RULE ? `<p class="how-raw" lang="en">${esc(fu.rule)}</p>` : "") +
    `<p class="how-k">${esc(F(S_.fusion.shown))}</p><ol class="how-fused">${(fu.shown || []).map((a) => `<li><span class="how-fact">${actLink(a.act_id)}</span>
      <span class="how-farts">${(a.articles || []).map((r) => `<span>${artLink(a.act_id, r.no)}${r.page ? ` <span class="how-pg">${esc(h.page(N(r.page)))}</span>` : ""}</span>`).join("")}</span></li>`).join("")}</ol>`, fu.ms));
  const sa = st.status || {}, er = st.errors || {};
  const ev = numIn(sa.engine, /([\d,]+) dated change events/);
  const errBy = Object.fromEntries((er.acts || []).map((a) => [a.act_id, a.confirmed || []]));
  const anyErr = (er.acts || []).some((a) => (a.confirmed || []).length);
  const kindName = (k) => (S.T.err && S.T.err.kind && S.T.err.kind[k]) || k;
  out.push(step("check", S_.check.h, esc(ev ? S_.check.p(N(ev)) : S_.check.pNoCount),
    `<ul class="how-status">${(sa.acts || []).map((a) => `<li><p class="how-shead">${actLink(a.act_id)} <span class="status ${esc(a.status)}">${esc(S.T.status[a.status] || a.status)}</span></p>
      <ul class="how-ev">${[...new Set(a.evidence || [])].map((e) => `<li>${evidenceHTML(e)}</li>`).join("")}</ul>
      ${(errBy[a.act_id] || []).length ? `<p class="how-err">${esc(F(S_.check.errorsIn + ": "))}${errBy[a.act_id].map((k) => esc(kindName(k))).join(S.lang === "ar" ? "، " : ", ")}</p>` : ""}</li>`).join("")}</ul>
     ${er.acts && !anyErr ? `<p class="how-noerr">${fx(esc(S_.check.noErrors(N(er.acts.length))))}</p>` : ""}`, sa.ms));
  const an = st.answer || {};
  let ans;
  if (an.prepared) {
    const judged = an.judged == null ? S_.answer.notJudged : /:\s*correct$/i.test(an.judged) ? S_.answer.judgedOk : null;
    ans = `<p>${fx(esc(S_.answer.prepared(I(an.id), an.match != null ? dec(an.match, 1) : "")))} ${judged ? fx(esc(judged)) : `${fx(esc(S_.answer.judgedOther("")))}<span lang="en">${esc(an.judged)}</span>`}</p>`;
  } else ans = `<p>${fx(esc(S_.answer.none))}</p>`;
  out.push(step("answer", S_.answer.h, "", `${ans}<p><a class="go" href="#/ask?q=${encodeURIComponent(x.question)}">${esc(F(S_.answer.link))}</a></p>`, null));
  return out.join("");
}

function evidenceHTML(e) {
  const h = H(), V = h.ev;
  if (/^no repeal or amendment found/i.test(e)) return esc(F(V.none));
  const m = /^(contrary provisions repealed|repeals articles|repeals|amends|completes) by (\S+)( \[acting act uncertain \(R2\): clause found in (\S+) p\.(\d+)\])? \((\d{4}-\d{2}-\d{2})(?:, ([\s\S]+))?\)$/.exec(e);
  if (!m) return `<span lang="en">${esc(e)}</span>`;
  const [, kind, by, , ufile, upage, date, rest] = m;
  const fn = { "contrary provisions repealed": V.contrary, "repeals articles": V.repeals_articles, repeals: V.repeals, amends: V.amends, completes: V.completes }[kind];
  const gz = (file, p) => `<a class="how-gz" href="${esc(pageHref(file, p))}">${esc(V.gz(I(issueOf(file)), S.T.edWord[edLang(file)], N(+p)))}</a>`;
  let quote = null, qArt = null;
  if (rest && rest.startsWith("{")) { try { const o = JSON.parse(rest); quote = o.quote || null; qArt = o.article || null; } catch {} }
  const byHTML = qArt ? V.byArt(actLink(by, false), `<a href="${esc(artHref(by, qArt))}">${esc(I(qArt))}</a>`) : actLink(by, false);
  let html = fx(fn(byHTML, esc(D(date))));
  if (ufile) html += " " + fx(V.uncertain(gz(ufile, upage)));
  if (rest) {
    const src = /^(\S+\.pdf) p\.(\d+)$/.exec(rest);
    if (src) html += " " + fx(V.source(gz(src[1], src[2])));
    else if (quote) html += lawHTML(String(quote).replace(/\s*\n\s*/g, " "), "p", "how-quote");
    else if (!rest.startsWith("{")) html += ` <span lang="en">${esc(rest)}</span>`;
  }
  return html;
}
