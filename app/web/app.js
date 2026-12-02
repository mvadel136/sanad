import { STR } from "./i18n.js";
import "./i18n3.js";
import { esc, issueOf, edLang, isGazette, textLang, typeName, actName, fmtDate, frFix } from "./fmt.js";
import { APP_VERSION } from "./site.js";
import { isoNums } from "./core.js";
import { S, $, $$, F, N, I, D, AN, api, getStats, getLandmarks, imgURL, pageHref, actHref, sourceText, statusChip, lawHTML, mailHTML, mailtoHref,
  crumbs, enNote, errorBox, placeholder, copyText, reduced, isPhone, vizT, nextLinks, list, artList, dateFields, readDate, errorText, pageHead } from "./core.js";
import { fold } from "./fmt.js";

const main = $("#main");
const T = () => S.T;

const LOGO = { ar: "img/mark.svg", fr: "img/mark.svg", en: "img/mark.svg" };
const LOGO_DARK = { ar: "img/mark-white.svg", fr: "img/mark-white.svg", en: "img/mark-white.svg" };

function renderChrome() {
  const t = T(), st = S.stats;
  document.documentElement.lang = S.lang;
  document.documentElement.dir = t.dir;
  document.title = S.lang === "ar" ? "سند · Sanad" : "Sanad · سند";
  $("#skip").textContent = t.skip;
  $("#not-official").textContent = F(t.notOfficial);
  $("#util").setAttribute("aria-label", t.utilLabel);
  $("#logo").src = LOGO[S.lang];
  $("#logo").alt = "";
  $("#brand-sub").innerHTML = `<span class="bs-name">${esc(t.gazName)}</span>${st ? `<span class="bs-yrs">${esc(I(`${st.totals.first_year}–${st.totals.last_year}`))}</span>` : ""}`;
  for (const a of $$("[data-nav]")) a.textContent = t.nav[a.dataset.nav] || t.nav2[a.dataset.nav];
  for (const el of $$("[data-tab]")) el.querySelector("span").textContent = el.dataset.tab === "chat" ? t.nav2.chatShort : t.nav[el.dataset.tab];
  for (const b of $$("[data-lang]")) b.setAttribute("aria-pressed", String(b.dataset.lang === S.lang));
  for (const n of $$(".langs, .head-lang")) n.setAttribute("aria-label", t.langLabel);
  $("#hs").placeholder = t.headSearch; $("#hs-label").textContent = t.headSearchLabel;
  $("#v-close-label").textContent = t.close;
  renderFooter(); renderMore();
}

function renderFooter() {
  const t = T(), f = t.foot, st = S.stats;
  const last = st && st.coverage && st.coverage.fr, lastYear = last && last.per_year[last.per_year.length - 1].year;
  const lm = S.marks && S.marks[S.lang === "ar" ? "ar" : "fr"], li = lm && lm.last;
  const latest = li ? f.base2d(I(li.number), D(li.date)) : last ? f.base2(I(last.last), lastYear) : "";
  $("#foot").innerHTML = `<div class="wrap">
    <div class="foot-grid">
      <div class="about-sanad"><span class="brand-mark"><img src="${LOGO_DARK[S.lang]}" alt="" width="40" height="40"><span class="brand-name" lang="ar">سند</span></span><p>${esc(F(f.about))}</p><p>${esc(F(f.notAdvice))}</p></div>
      <div><h2>${esc(f.hSearch)}</h2><ul><li><a href="#/ask">${esc(f.ask)}</a></li><li><a href="#/chat">${esc(t.nav2.chat)}</a></li><li><a href="#/texts">${esc(f.find)}</a></li><li><a href="#/texts#browse">${esc(f.browse)}</a></li><li><a href="#/sources">${esc(t.nav2.sources)}</a></li><li><a href="#/glossary">${esc(f.gloss)}</a></li></ul></div>
      <div><h2>${esc(f.hJournal)}</h2><ul><li><a href="#/explore#numbers">${esc(f.numbers)}</a></li><li><a href="#/explore#life">${esc(f.life)}</a></li><li><a href="#/explore/network">${esc(f.network)}</a></li><li><a href="#/explore#decrees">${esc(f.series)}</a></li><li><a href="#/explore/data">${esc(t.ex2.data)}</a></li><li><a href="#/errors">${esc(f.errors)}</a></li></ul></div>
      <div><h2>${esc(f.hSanad)}</h2><ul><li><a href="#/about">${esc(t.v3.aboutLink)}</a></li><li><a href="#/how">${esc(t.v3.howLink)}</a></li><li><a href="#/exercise">${esc(t.v3.exLink)}</a></li><li><a href="#/for-institutions">${esc(f.inst)}</a></li><li><a href="#/method">${esc(f.method)}</a></li><li><a href="#/coverage">${esc(f.cover)}</a></li><li><a href="#/legal">${esc(f.legal)}</a></li></ul></div>
      <div class="write"><h2>${esc(f.hWrite)}</h2><p style="margin:0">${esc(F(f.write))}</p><p class="mail-line">${mailHTML()}</p><a class="how" href="#/coverage#send">${esc(f.how)}</a></div>
    </div>
    <ul class="colophon" aria-label="${esc(f.colophon)}"><li class="auth">${esc(F(f.base1))}</li>${latest ? `<li>${esc(F(latest))}</li>` : ""}<li>${esc(F(f.base3))}</li>${st && st.generated ? `<li>${esc(F(f.data(D(st.generated), APP_VERSION)))}</li>` : ""}</ul>
  </div>`;
}

function renderMore() {
  const t = T(), f = t.foot;
  $("#more").setAttribute("aria-label", t.nav.more);
  $("#more-in").innerHTML = `<div class="sheet-grip" aria-hidden="true"></div>
    <div class="sheet-top"><h2 id="more-title">${esc(t.nav.more)}</h2><button type="button" class="icon-btn" data-close-more><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg><span class="sr">${esc(t.close)}</span></button></div>
    <ul>${[["#/errors", f.errors], ["#/sources", t.nav2.sources], ["#/for-institutions", f.inst], ["#/institutions", t.v3.dirLink], ["#/coverage", f.cover], ["#/method", f.method], ["#/glossary", f.gloss], ["#/about", t.v3.aboutLink], ["#/legal", f.legal]]
      .map(([h, l]) => `<li><a href="${h}"${location.hash.split(/[?#]/)[1] === h.slice(2) ? ' aria-current="page"' : ""}>${esc(l)}</a></li>`).join("")}</ul>
    <p class="sheet-mail">${esc(f.hWrite)}${S.lang === "fr" ? " :" : ":"} ${mailHTML()}</p>
    <p class="sheet-note">${esc(F(t.notOfficial))}</p>`;
}
$("#more").addEventListener("click", (e) => { if (e.target.closest("[data-close-more], a")) $("#more").close(); });
$('[data-tab="more"]').addEventListener("click", () => { renderMore(); $("#more").showModal(); });

for (const b of $$("[data-lang]")) {
  b.addEventListener("click", () => {
    S.lang = b.dataset.lang; S.T = STR[S.lang];
    try { localStorage.setItem("sanad.lang", S.lang); } catch {}
    renderChrome(); route({ keepScroll: true });
  });
}
$("#head-search").addEventListener("submit", (e) => { e.preventDefault(); const v = $("#hs").value.trim(); if (v.length >= 2) { $("#hs").value = ""; go(`/ask?q=${encodeURIComponent(v)}`); } });

document.addEventListener("click", (e) => {
  const a = e.target.closest('a[href^="#/"]');
  if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey) return;
  const [path, anchor] = splitHash(a.getAttribute("href").slice(1));
  const dec = (x) => { try { return decodeURIComponent(x); } catch { return x; } };
  if (anchor && dec(path) === dec(splitHash(location.hash.slice(1) || "/")[0])) {
    e.preventDefault();
    history.replaceState(null, "", a.getAttribute("href"));
    scrollToAnchor(anchor);
  }
});
function scrollIntoViewAsync(el, options) {
  const r = el.scrollIntoView(options);
  if (r instanceof Promise) return r;
  return new Promise((resolve) => {
    let t;
    const finish = () => { clearTimeout(t); removeEventListener("scrollend", finish); removeEventListener("scroll", onScroll); resolve(); };
    const onScroll = () => { clearTimeout(t); t = setTimeout(finish, 120); };
    addEventListener("scrollend", finish, { once: true });
    addEventListener("scroll", onScroll, { passive: true });
    t = setTimeout(finish, 120);
  });
}
let anchorToken = 0;
async function scrollToAnchor(id) {
  const el = document.getElementById(id);
  if (!el) return;
  for (let d = el.closest("details"); d; d = d.parentElement && d.parentElement.closest("details")) d.open = true;
  const tok = ++anchorToken;
  await scrollIntoViewAsync(el, { behavior: reduced() ? "auto" : "smooth", block: "start" });
  if (tok !== anchorToken) return;
  const top = el.getBoundingClientRect().top;
  if (top < -8 || top > innerHeight * 0.4) el.scrollIntoView({ behavior: "auto", block: "start" });
  const h = el.matches("h1,h2,h3,section,article,div") ? el : null;
  if (h) { if (!h.hasAttribute("tabindex")) h.setAttribute("tabindex", "-1"); h.focus({ preventScroll: true }); }
}

export function go(hash) { location.hash = hash; }
function splitHash(h) { const i = h.indexOf("#"); return i < 0 ? [h, ""] : [h.slice(0, i), h.slice(i + 1)]; }
function parseHash() {
  const [route_, anchor] = splitHash(location.hash.replace(/^#/, "") || "/");
  const [path, qs] = route_.split("?");
  return { parts: path.split("/").filter(Boolean).map(decodeURIComponent), q: new URLSearchParams(qs || ""), anchor, key: route_ };
}
const NAV_OF = { ask: "ask", q: "ask", chat: "chat", texts: "texts", act: "texts", sources: "texts", source: "texts", categories: "texts", kinds: "texts", explore: "explore", coverage: "explore", errors: "errors", institutions: "inst", directory: "inst", institution: "inst", "for-institutions": "inst", how: "explore" };
const TAB_OF = { "": "home", ask: "ask", q: "ask", chat: "chat", texts: "texts", act: "texts", sources: "texts", source: "texts", categories: "texts", kinds: "texts", explore: "explore", coverage: "explore", errors: "more", institutions: "more", directory: "more", institution: "more", "for-institutions": "more", how: "explore", method: "more", glossary: "more", legal: "more", about: "more" };
let routeToken = 0, firstPaint = true, activeTransition = null, bgKey = null, viewerFromApp = false;

async function route(opts = {}) {
  const { parts, q, anchor, key } = parseHash();
  const p0 = parts[0] || "";
  if (p0 === "q") { history.replaceState(null, "", `#/ask?${q.toString()}`); return route(); }
  if (p0 === "page" && parts.length >= 3) {
    if (bgKey === null) { viewerFromApp = !firstPaint; bgKey = viewerFromApp ? lastKey : "/"; if (!viewerFromApp || !main.innerHTML) await render("", [], new URLSearchParams(), ""); }
    firstPaint = false;
    return openViewer(parts[1], +parts[2]);
  }
  if ($("#viewer").open) closeViewerByRoute();
  if (bgKey !== null && key === bgKey && !opts.keepScroll) { bgKey = null; lastKey = key; return; }
  bgKey = null;
  const nav = NAV_OF[p0];
  for (const a of $$("[data-nav]")) { if (a.dataset.nav === nav) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); }
  const tab = TAB_OF[p0] || "";
  for (const a of $$("[data-tab]")) { if (a.dataset.tab === tab) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); }
  $("#head").toggleAttribute("data-nosearch", p0 === "" || p0 === "ask" || p0 === "chat");
  const token = ++routeToken;
  let rendered;
  const run = () => (rendered = (async () => {
    await render(p0, parts, q, anchor);
    if (token !== routeToken) return;
    if (anchor) requestAnimationFrame(() => scrollToAnchor(anchor));
    else if (!opts.keepScroll) window.scrollTo(0, 0);
    if (!firstFocus) { const h = main.querySelector("h1"); if (h) { h.setAttribute("tabindex", "-1"); h.focus({ preventScroll: true }); } }
    firstFocus = false;
  })());
  lastKey = key;
  if (firstPaint || opts.keepScroll || !document.startViewTransition || reduced()) { firstPaint = false; return run(); }
  if (activeTransition) activeTransition.skipTransition();
  const vt = (activeTransition = document.startViewTransition(() => Promise.race([run(), new Promise((r) => setTimeout(r, 150))])));
  vt.ready.catch(() => {}); vt.updateCallbackDone.catch(() => {});
  vt.finished.catch(() => {}).finally(() => { if (activeTransition === vt) activeTransition = null; });
}
let lastKey = "/", firstFocus = true, closingByRoute = false;
function closeViewerByRoute() { closingByRoute = true; $("#viewer").close(); }
addEventListener("hashchange", () => route());

async function render(p0, parts, q, anchor) {
  main.onclick = null;
  try {
    switch (p0) {
      case "": return (await import("./home.js")).renderHome(main);
      case "ask": return q.get("q") ? viewAnswer(q.get("q")) : viewAsk();
      case "chat": return (await import("./chat.js")).renderChat(main, q.get("q") || "");
      case "sources": return (await import("./sources.js")).renderSources(main, q);
      case "source": return (await import("./sources.js")).renderSource(main, parts[1], q.get("p"));
      case "texts": return viewTexts(q);
      case "act": return viewAct(parts.slice(1).join("/"), q.get("on"));
      case "explore": return (await import("./explore.js")).renderExplore(main, parts[1] || "");
      case "coverage": return (await import("./contribute.js")).renderCoverage(main);
      case "errors": return viewErrors(q.get("k") || "");
      case "institutions": return (await import("./directory.js")).renderDirectory(main, q);
      case "glossary": return (await import("./info.js")).renderGlossary(main, anchor);
      case "method": return (await import("./about.js")).renderMethod(main);
      case "legal": return (await import("./about.js")).renderLegal(main);
      case "about": return (await import("./about.js")).renderAbout(main);
      case "categories": return parts[1] ? (await import("./categories.js")).renderCategory(main, parts[1], q) : (await import("./categories.js")).renderCategories(main, q);
      case "directory": return (await import("./directory.js")).renderDirectory(main, q);
      case "institution": return (await import("./directory.js")).renderInstitution(main, parts.slice(1).join("/"), q);
      case "for-institutions": return (await import("./info.js")).renderInstitutions(main);
      case "how": return (await import("./how.js")).renderHow(main, q);
      case "exercise": return (await import("./exercise.js")).renderExercise(main, q);
      case "kinds": return (await import("./kinds.js")).renderKind(main, parts[1] || "", q);
      default: return viewNotFound();
    }
  } catch (err) {
    console.warn(err);
    errorBox(main, () => route(), err);
  }
}

function viewNotFound() {
  const t = T().nf;
  for (const a of $$("[data-tab]")) a.removeAttribute("aria-current");
  const t2 = T().nf2;
  main.innerHTML = pageHead(`<h1>${esc(F(t.h1))}</h1><p class="lede">${esc(F(t2.p))}</p>
    <div class="nf-search">${askForm("nfform")}</div>`,
    `<ul class="nf-links"><li><a class="go" href="#/">${esc(t.home)}</a></li><li><a class="go" href="#/ask">${esc(t2.ask)}</a></li><li><a class="go" href="#/texts">${esc(t.texts)}</a></li><li><a class="go" href="#/explore">${esc(t2.explore)}</a></li><li><a class="go" href="#/chat">${esc(T().nav2.chat)}</a></li></ul>`, "nf");
  wireAsk($("#nfform"));
}

export function paneHTML() { return `<figure class="pane" id="pane" aria-live="polite"></figure>`; }
export function showPane(f, p, src) {
  const pane = $("#pane");
  if (!pane || isPhone()) return;
  pane.classList.remove("in"); void pane.offsetWidth;
  const meta = src || { file: f, page: p };
  pane.innerHTML = `<a class="sheet" href="${pageHref(f, p)}" data-page="${esc(f)}|${p}"><img src="${imgURL(f, p, 1000)}" alt="${esc(sourceText(meta))}" decoding="async"></a>
    <figcaption><b>${esc(T().ans.pagePane)}</b>${esc(F(sourceText(meta)))}</figcaption>`;
  pane.classList.add("in");
}
function paneNoPage(meta) {
  const pane = $("#pane");
  if (!pane || isPhone()) return;
  pane.classList.remove("in"); void pane.offsetWidth;
  pane.innerHTML = `<div class="pane-none"><p><b>${esc(T().ans.pagePane)}</b></p><p>${esc(F(T().ans.noPage))}</p><p class="small muted">${esc(F(sourceText(meta)))}</p></div>`;
  pane.classList.add("in");
}
export function wireCommon(root = main) {
  root.onclick = (e) => {
    const b = e.target.closest("[data-page]");
    if (b) { e.preventDefault(); const [f, p] = b.dataset.page.split("|"); go(`/page/${encodeURIComponent(f)}/${p}`); return; }
    const back = e.target.closest("[data-back]");
    if (back) { const chip = $(`.ref[data-ref="${back.dataset.back}"]`); if (chip) { chip.scrollIntoView({ behavior: reduced() ? "auto" : "smooth", block: "center" }); chip.focus({ preventScroll: true }); } return; }
    const r = e.target.closest("[data-ref]");
    if (r) {
      const li = $(`#src-${r.dataset.ref}`);
      if (li) {
        li.scrollIntoView({ behavior: reduced() ? "auto" : "smooth", block: "center" });
        $$(".src.target").forEach((x) => x.classList.remove("target"));
        li.classList.add("target"); setTimeout(() => li.classList.remove("target"), 2400);
        li.focus({ preventScroll: true });
        const meta = JSON.parse(li.dataset.src || "null");
        const btn = li.querySelector("[data-page]");
        if (btn) { const [f, p] = btn.dataset.page.split("|"); showPane(f, +p, meta); } else paneNoPage(meta || {});
      }
    }
  };
}

const CITIZEN = {
  "travail-famille": { ar: ["ما هي مدة عطلة الأمومة؟"], fr: ["Quelle est la durée du congé de maternité ?", "Quelle est la durée de la période d'essai ?", "Quel est l'âge du mariage ?"] },
  "etat-civil-justice": { ar: ["ما هي عقوبة السرقة؟"], fr: [] },
};
const SUBJECT_ORDER = ["travail-famille", "donnees-personnelles", "numerique-telecom", "marches-publics", "finances-controle", "fonction-publique", "foncier-domaine", "peche-mines-environnement", "etat-civil-justice", "institutions"];
let suggestCache = null;
function askForm(id, value = "", big = true) {
  const t = T(), iid = id === "askform" ? "q" : id + "-q";
  return `<form class="ask" role="search" id="${id}" novalidate><label class="sr" for="${iid}">${esc(t.ask.label)}</label>
    <input id="${iid}" name="q" type="search" enterkeyhint="search" autocomplete="off" placeholder="${esc(t.home.askPh)}" dir="auto" minlength="2" value="${esc(value)}" aria-describedby="${iid}-err">
    <button class="btn" type="submit">${esc(t.search)}</button><p class="field-err" id="${iid}-err" role="alert" hidden></p></form>`;
}
export function wireAsk(form, to = (v) => `/ask?q=${encodeURIComponent(v)}`) {
  form.noValidate = true;
  const input = form.querySelector("input"), err = form.querySelector(".field-err");
  input.addEventListener("input", () => { if (err) err.hidden = true; input.removeAttribute("aria-invalid"); });
  form.onsubmit = (e) => {
    e.preventDefault(); const v = input.value.trim();
    if (v.length >= 2) return go(to(v));
    if (err) { err.textContent = T().ask.emptySubmit; err.hidden = false; } input.setAttribute("aria-invalid", "true"); input.focus();
  };
}
export function modeTag(m) {
  const A = T().ask;
  return `<span class="mk ${m === "prepared" ? "prep" : "noai"}" title="${esc(m === "prepared" ? A.preparedTip : A.noAiTip)}">${esc(m === "prepared" ? A.prepared : A.noAi)}</span>`;
}
async function viewAsk() {
  const t = T(), A = t.ask;
  main.innerHTML = `${pageHead(`<h1>${esc(A.h1)}</h1>
      <div style="margin-block-start:var(--s5)">${askForm("askform")}</div>
      <p class="hint">${esc(F(A.hint))}</p>${enNote()}
      <p class="chat-line">${esc(F(t.ask2.chatLine))} <a class="go" href="#/chat">${esc(t.ask2.chatGo)}</a></p>`,
      `<h2 class="ph-h">${esc(t.ask2.threeH)}</h2><dl class="modes">${t.ask2.modes.map(([m, d]) => `<div><dt>${m === "chat" ? `<span class="mk ai-tag">${esc(t.ask2.tagChat)}</span>` : modeTag(m === "noai" ? "texts" : m)}</dt><dd>${esc(F(d))}</dd></div>`).join("")}</dl><p class="row"><a class="go" href="#/how">${esc(t.v3.howLink)}</a><a class="go" href="#/method#answers">${esc(A.method)}</a></p>`, "ask-head")}
    <section class="band"><div class="wrap"><h2>${esc(A.exH)}</h2><div class="subjects" id="examples" aria-busy="true"></div></div></section>`;
  wireAsk($("#askform"));
  try {
    suggestCache = suggestCache || (await api("/api/suggest?by=subject"));
    const box = $("#examples"); if (!box) return;
    const prim = S.lang === "ar" ? "ar" : "fr", sec = prim === "ar" ? "fr" : "ar";
    const html = SUBJECT_ORDER.map((k) => {
      const prep = suggestCache[k] || { ar: [], fr: [] }, cit = CITIZEN[k] || { ar: [], fr: [] };
      let items = [...cit[prim].map((q) => [q, "texts"]), ...prep[prim].map((q) => [q, "prepared"])];
      if (items.length < 2) items = items.concat([...cit[sec].map((q) => [q, "texts"]), ...prep[sec].map((q) => [q, "prepared"])]);
      items = items.slice(0, 4);
      if (!items.length) return "";
      const li = ([q, m]) => { const l = textLang(q); return `<li lang="${l}" dir="${l === "ar" ? "rtl" : "ltr"}"><a href="#/ask?q=${encodeURIComponent(q)}" data-mode="${m}">${esc(l === "fr" ? frFix(q) : q)}</a>\u00a0${modeTag(m)}</li>`; };
      const own = items.filter(([q]) => textLang(q) === prim), other = items.filter(([q]) => textLang(q) !== prim);
      return `<div><h3>${esc(A.subjects[k])}</h3>${own.length ? `<ul>${own.map(li).join("")}</ul>` : ""}${other.length ? `${own.length ? `<p class="sub-l">${esc(S.lang === "ar" ? A.inFrench : A.inArabic)}</p>` : ""}<ul>${other.map(li).join("")}</ul>` : ""}</div>`;
    }).join("");
    box.innerHTML = html + `<p class="legend-l">${esc(F(A.legend))}</p>`; box.removeAttribute("aria-busy");
  } catch (err) { const box = $("#examples"); if (box) { box.removeAttribute("aria-busy"); box.innerHTML = `<p>${esc(F(errorText(err)))}</p>`; } }
}

let lastAnswer = null;
async function viewAnswer(q) {
  const t = T();
  S.lastQ = q;
  main.innerHTML = qHead(q) + `<div class="wrap"><p class="muted" role="status">${esc(t.ans.searching)}</p></div>${placeholder(5)}`;
  wireQHead();
  let r;
  if (lastAnswer && lastAnswer.q === q) r = lastAnswer.r;
  else {
    try { r = await api(`/api/ask?q=${encodeURIComponent(q)}&ui=${S.lang}`); } catch (err) { return errorBox(main, () => viewAnswer(q), err); }
    lastAnswer = { q, r };
  }
  if (parseHash().q.get("q") !== q) return;
  if (r.mode === "prepared") renderPrepared(r); else renderTextsAnswer(r);
}
function qHead(q) {
  const t = T();
  return `<section class="page-head q-head"><div class="wrap">
    ${crumbs([[t.crumbHome, "#/"], [t.nav.ask, "#/ask"], [q, ""]])}
    <h1 dir="auto" lang="${textLang(q)}">${esc(q)}</h1>
    <div class="row"><button type="button" class="linkish" id="edit-q" aria-expanded="false" aria-controls="edit-form">${esc(t.ans.edit)}</button></div>
    <div class="edit-q" id="edit-form">${askForm("ask2", q)}</div>
    ${enNote()}
  </div></section>`;
}
function wireQHead() {
  const b = $("#edit-q"), f = $("#edit-form");
  if (!b) return;
  b.onclick = () => { const on = !f.classList.contains("on"); f.classList.toggle("on", on); b.setAttribute("aria-expanded", String(on)); if (on) f.querySelector("input").focus(); };
  wireAsk($("#ask2"));
}
function ansFoot(noAi, q = S.lastQ || "") {
  const t = T();
  return `<p class="to-chat"><a class="btn quiet small" href="#/chat?q=${encodeURIComponent(q)}">${esc(t.ans2.toChat)}</a></p><div class="ans-foot">${noAi ? `<p id="foot-noai">${esc(F(t.ans.footNoAi))}</p>` : ""}<a class="go" href="#/method#answers">${esc(t.ans.how)}</a><a class="go" href="${esc(mailtoHref(t.reportSubject(S.lastQ || ""), location.href))}">${esc(t.ans.report)}</a></div>`;
}
function artText(a) { const l = (a.label || "").trim(); let x = a.text || ""; if (l && x.startsWith(l)) x = x.slice(l.length).replace(/^[\s:.\-—–]+/, ""); return x; }

const DOC_ICON = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/></svg>`;
const WEB_ICON = `<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.6 2.5 2.6 14.5 0 17M12 3.5c-2.6 2.5-2.6 14.5 0 17"/></svg>`;
export function sourceItem(s, i, quote, pre = "") {
  const t = T();
  const gaz = (!s.type || s.type === "gazette") && isGazette(s.file);
  const hasPage = !!(s.file && s.page && (gaz || (s.type === "doc" && s.has_page !== false) || (!s.type && /\.pdf$/i.test(s.file))));
  const meta = { file: s.file, page: s.page, issue: s.issue, pub_date: s.pub_date, type: gaz ? "gazette" : s.type, name: s.name, kb: s.kb, lang: s.lang };
  const label = F(sourceText(meta));
  return `<li class="src" id="src-${pre}${i}" tabindex="-1" data-src="${esc(JSON.stringify(meta))}">
    ${hasPage ? `<img class="thumb" loading="lazy" decoding="async" src="${imgURL(s.file, s.page, 480)}" alt="">` : `<span class="thumb icon">${s.type === "ige_page" || s.type === "ige_text" ? WEB_ICON : DOC_ICON}</span>`}
    <div><h3><span class="n">[${i}]</span>${esc(label)}</h3>
      ${quote ? lawHTML(quote) : ""}
      <div class="row">${hasPage ? `<button type="button" class="btn quiet small" data-page="${esc(s.file)}|${s.page}">${esc(t.seePage)}</button>` : ""}${s.act ? `<a class="btn quiet small" href="${actHref(s.act)}">${esc(t.openText)}</a>` : ""}${s.chip ? `<button type="button" class="linkish small" data-back="${s.chip}">${esc(t.ans.backToText)}</button>` : ""}</div>
    </div></li>`;
}

export const refNorm = (s) => String(s || "").replace(/\[(\d{1,2})\s*[,،:;]\s*([^\]\[]{1,80})\]/g, "[$1] ($2)")
  .replace(/\b(pages?)\s+PDF\s+(\d+(?:\s*(?:[-–]|à)\s*\d+)?)/g, "$1 $2 du fichier")
  .replace(/\bp\.\s*PDF\s*(\d+)|\bPDF\s+p\.\s*(\d+)/g, (m, a, b) => `p. ${a || b} du fichier`);

export function md(text, num, pre = "") {
  const lines = esc(refNorm(text)).split(/\n/);
  let html = "", list = false, k = 0;
  const inline = (s) => s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/\[(\d{1,2})\]/g, (m, n) => (num.has(+n) ? `<button type="button" class="ref" id="ref-${pre}${++k}" data-ref="${pre}${num.get(+n)}" aria-label="${esc(T().ans.sources)} ${num.get(+n)}">${num.get(+n)}</button>` : m));
  for (const raw of lines) {
    const l = raw.trim();
    if (/^[-*•]\s+/.test(l)) { if (!list) { html += "<ul>"; list = true; } html += `<li>${inline(l.replace(/^[-*•]\s+/, ""))}</li>`; continue; }
    if (list) { html += "</ul>"; list = false; }
    if (!l) continue;
    if (/^#{1,4}\s/.test(l)) { html += `<p><strong>${inline(l.replace(/^#{1,4}\s/, ""))}</strong></p>`; continue; }
    html += `<p>${inline(l)}</p>`;
  }
  return html + (list ? "</ul>" : "");
}

function renderPrepared(r) {
  const t = T(), A = t.ans;
  const order = [...new Set([...refNorm(r.answer).matchAll(/\[(\d{1,2})\]/g)].map((m) => +m[1]))].filter((n) => n >= 1 && n <= r.sources.length);
  const num = new Map(order.map((n, i) => [n, i + 1]));
  const ok = r.verify && r.verify.ok;
  const al = textLang(r.answer);
  const unchecked = [...(r.verify?.unsupported_numbers || []), ...(r.verify?.unsupported_act_numbers || [])];
  const notice = r.manual_check ? `${A.preparedBase} ${A.readByHand} ` : r.bank && r.bank_check ? t.bank.label(r.bank_check, N) : ok ? A.prepared : A.preparedUnchecked(list(unchecked, false));
  const srcs = order.map((n) => ({ ...(r.sources[n - 1] || {}), n: num.get(n), chip: num.get(n) }));
  const asked = r.asked && fold(r.asked) !== fold(r.question) ? r.asked : null;
  main.innerHTML = qHead(asked || r.question) + `<div class="wrap"><div class="split"><div>
      <div class="notice ${ok || r.manual_check ? "" : "warn"}"><p>${esc(F(notice))}${r.manual_check ? `<span lang="fr" dir="auto">${esc(r.manual_check)}</span>` : ""}</p>
        ${asked ? `<p class="small">${esc(F(A.preparedFor))} <span lang="${textLang(r.question)}" dir="auto">${esc(textLang(r.question) === "fr" ? frFix(r.question) : r.question)}</span></p>` : ""}</div>
      ${(r.cards || []).length ? `<div class="cards-line" aria-label="${esc(A.namedActs)}">${r.cards.map((c) => `<a href="${actHref(c.act_id, c.on)}">${esc(AN(c.type, c.number, c.year) + (String(c.act_id).includes("@") && c.date ? ` (${D(c.date)})` : ""))}</a>${statusChip(c.status, c.on)}`).join("")}</div>` : ""}
      <article class="answer" lang="${al}" dir="${al === "ar" ? "rtl" : "ltr"}">${md(r.answer, num)}${r.cut ? `<p class="cut-note" lang="${S.lang}" dir="${t.dir}">${esc(F(A.cut))}</p>` : ""}</article>
      ${(r.notes || []).map((n) => (typeof n === "string" ? n : n[S.lang] || n.fr || n.en || n.ar || "")).filter(Boolean).map((n) => `<p class="note-cur" lang="${S.lang}" dir="${t.dir}">${esc(F(n))}</p>`).join("")}
      <p><button type="button" class="btn quiet small" id="copy-ans">${esc(A.copyAnswer)}</button></p>
      <h2 style="margin-block:var(--s6) var(--s3)">${esc(A.sources)}</h2>
      <ol class="sources">${srcs.map((s) => sourceItem(s, s.n)).join("")}</ol>
      ${ansFoot(false)}
    </div>${paneHTML()}</div></div>`;
  wireQHead(); wireCommon();
  $("#copy-ans").onclick = (e) => copyText(`${r.question}\n\n${refNorm(r.answer).replace(/\[(\d{1,2})\]/g, (m, n) => (num.has(+n) ? `[${num.get(+n)}]` : m))}${r.cut ? "\n\n" + A.cut : ""}\n\n${A.sources}:\n${srcs.map((s) => `[${s.n}] ${sourceText({ ...s, type: isGazette(s.file) ? "gazette" : s.type })}`).join("\n")}\n\n${location.href}`, e.currentTarget);
  const first = srcs.find((s) => s.file && s.page && (isGazette(s.file) || s.type === "doc"));
  if (first) showPane(first.file, first.page, first);
}

function actBlock(c, i) {
  const t = T(), A = t.ans;
  const arts = c.articles || [];
  const firstPage = arts.length && arts[0].page ? arts[0].page : c.page;
  const changed = ["amended", "partly_repealed_contrary_provisions"].includes(c.status);
  const al = artList(arts);
  return `<section class="act" aria-labelledby="act-${i}">
    <h3 id="act-${i}"><a href="${actHref(c.act_id, c.on)}">${esc(AN(c.type, c.number, c.year) + (String(c.act_id).includes("@") && c.date ? ` (${D(c.date)})` : ""))}</a>${al ? ` <span class="muted small">· ${esc(al)}</span>` : ""}</h3>
    ${c.title ? lawHTML(c.title, "p", "title") : ""}${titleEN(c)}
    <p class="src-line">${esc(F(sourceText({ file: c.file, page: firstPage, issue: c.issue, pub_date: c.pub_date })))}</p>
    <div class="row" id="st-${i}">${statusChip(c.status, c.on)}</div>
    ${changed ? `<p class="warn-text small">${esc(F(arts.length ? A.amended : A.amendedText))}</p>` : ""}
    ${arts.map((a) => { const l = textLang(a.text); return `<div class="slip" lang="${l}" dir="${l === "ar" ? "rtl" : "ltr"}"><b>${esc(a.label || t.article + " " + a.no)}</b>${lawHTML(artText(a).slice(0, 700) + (artText(a).length > 700 ? "…" : ""), "p")}</div>`; }).join("")}
    ${i === 0 ? `<div id="card-0"></div>` : ""}
    ${i === 0 ? `<button type="button" class="page-win" data-page="${esc(c.file)}|${firstPage}" aria-label="${esc(t.seePage)}"><img loading="lazy" src="${imgURL(c.file, firstPage, 480)}" alt=""></button>` : ""}
    <div class="row"><button type="button" class="btn quiet small" data-page="${esc(c.file)}|${firstPage}">${esc(t.seePage)}</button><a class="btn quiet small" href="${actHref(c.act_id, c.on)}">${esc(t.openText)}</a></div>
    ${i === 0 ? `<form class="date-ctl" data-act="${esc(c.act_id)}" data-i="${i}" novalidate>${dateFields(`on-${i}`, c.on, F(A.onDate))}<button class="btn quiet small" type="submit">${esc(A.onDateBtn)}</button></form>` : ""}
  </section>`;
}

function renderTextsAnswer(r) {
  const t = T(), A = t.ans;
  const nothing = !r.acts.length && !r.pages.length;
  const [first, ...others] = r.acts;
  const near = (r.near || []).length ? `<div class="notice near"><p>${esc(F(A.near))}</p><ul>${r.near.map((q) => `<li><a href="#/ask?q=${encodeURIComponent(q)}" lang="${textLang(q)}" dir="auto">${esc(textLang(q) === "fr" ? frFix(q) : q)}</a></li>`).join("")}</ul></div>` : "";
  main.innerHTML = qHead(r.question) + `<div class="wrap"><div class="split"><div>
      ${nothing ? "" : `<div class="notice"><p>${esc(F(A.noAi))} <a class="go" href="#/method#answers">${esc(A.how)}</a></p></div>`}
      ${near}
      ${nothing ? `<div class="empty-state"><p class="empty">${esc(F(A.nothing))}</p><p class="row"><a class="btn quiet" href="#/ask">${esc(A.examples)}</a><a class="btn quiet" href="#/texts">${esc(t.foot.find)}</a></p></div>` : ""}
      ${first ? `<h2 style="font-size:var(--t-xl);margin-block:var(--s5) 0">${esc(first.exact ? A.exactH : A.closest)}</h2>${actBlock(first, 0)}` : ""}
      ${others.length ? `<details class="fold"${first && first.exact && others[0].exact ? " open" : ""}><summary>${esc(A.others(N(others.length)))}</summary>${others.map((c, i) => actBlock(c, i + 1)).join("")}</details>` : ""}
      ${r.pages.length ? `<details class="fold"${first ? "" : " open"}><summary>${esc(A.pages(N(r.pages.length)))}</summary><ol class="sources">${r.pages.map((p, i) => sourceItem({ file: p.file, page: p.page, issue: p.issue, pub_date: p.pub_date }, i + 1, p.excerpt)).join("")}</ol></details>` : ""}
      ${(r.other_sources || []).length ? otherSourcesHTML(r.other_sources) : ""}
      ${ansFoot(true)}
    </div>${paneHTML()}</div></div>`;
  wireQHead(); wireCommon();
  for (const f of $$("form.date-ctl")) f.onsubmit = async (e) => {
    e.preventDefault();
    const v = readDate(`on-${f.dataset.i}`); if (!v) return;
    const box = $(`#st-${f.dataset.i}`);
    try { const st = await api(`/api/status/${encodeURIComponent(f.dataset.act)}?on=${v}`); box.innerHTML = statusChip(st.status, v); box.setAttribute("aria-live", "polite"); }
    catch (err) { box.innerHTML = `<span class="small" role="alert">${esc(F(errorText(err)))}</span>`; }
  };
  if (first) api(`/api/card/${encodeURIComponent(first.act_id)}`).then((x) => {
    const slot = $("#card-0"); if (!slot || !x.card) return;
    slot.innerHTML = cardHTML(x.card, first.act_id, false);
    const fn = $("#foot-noai"); if (fn) fn.textContent = F(t.ans2.footCard);
  }).catch(() => {});
  const a0 = first && (first.articles || [])[0];
  if (first) showPane(first.file, a0 && a0.page ? a0.page : first.page, { file: first.file, page: a0 && a0.page ? a0.page : first.page, issue: first.issue, pub_date: first.pub_date });
  else if (r.pages[0]) showPane(r.pages[0].file, r.pages[0].page, r.pages[0]);
}

const SECTORS = {
  "Fonction publique / travail": ["الوظيفة العمومية والعمل", "Civil service and labour"], "Intérieur / décentralisation": ["الداخلية واللامركزية", "Interior and decentralisation"],
  "Défense": ["الدفاع", "Defence"], "Présidence / Premier ministère / Gouvernement": ["الرئاسة والوزارة الأولى والحكومة", "Presidency, Prime Minister's office, Government"],
  "Économie / plan / commerce": ["الاقتصاد والتخطيط والتجارة", "Economy, planning and trade"], "Éducation / enseignement / recherche": ["التعليم والبحث", "Education and research"],
  "Justice": ["العدل", "Justice"], "Finances / budget": ["المالية والميزانية", "Finance and budget"], "Mines / pétrole / énergie / industrie": ["المعادن والنفط والطاقة والصناعة", "Mines, oil, energy and industry"],
  "Culture / communication / affaires islamiques": ["الثقافة والاتصال والشؤون الإسلامية", "Culture, communication and Islamic affairs"], "Santé / affaires sociales": ["الصحة والشؤون الاجتماعية", "Health and social affairs"],
  "Affaires étrangères": ["الشؤون الخارجية", "Foreign affairs"], "Équipement / transports": ["التجهيز والنقل", "Infrastructure and transport"], "Pêche / mer": ["الصيد والبحر", "Fisheries and the sea"],
  "Autre / non classé": ["أخرى / غير مصنّف", "Other / not classified"], "Hydraulique / eau": ["المياه", "Water"], "Agriculture / élevage / développement rural": ["الزراعة والتنمية الريفية", "Agriculture, livestock and rural development"],
  "Habitat / urbanisme / foncier": ["الإسكان والعمران والعقار", "Housing, urban planning and land"], "Jeunesse / sports": ["الشباب والرياضة", "Youth and sports"], "Environnement": ["البيئة", "Environment"],
  "Tourisme / artisanat": ["السياحة والصناعة التقليدية", "Tourism and crafts"], "Postes / télécommunications / numérique": ["البريد والاتصالات والرقمنة", "Post, telecoms and digital"], "Femme / famille / action sociale": ["المرأة والأسرة والعمل الاجتماعي", "Women, family and social action"],
};
const sectorLabel = (s) => (S.lang === "fr" ? s : (SECTORS[s] || [s, s])[S.lang === "ar" ? 0 : 1]);
const TYPE_ORDER = ["loi", "ordonnance", "décret", "arrêté", "décision", "circulaire", "délibération"];
let facets = null;

async function viewTexts(q) {
  const t = T(), X = t.texts;
  const P = Object.fromEntries(["q", "type", "from", "to", "sector", "sort", "edition"].map((k) => [k, (q.get(k) || "").trim()]).filter(([, v]) => v));
  let swapped = false;
  if (P.from && P.to && +P.from > +P.to) { [P.from, P.to] = [P.to, P.from]; swapped = true; }
  const any = Object.keys(P).length > 0;
  main.innerHTML = `${pageHead(`${any ? crumbs([[t.crumbHome, "#/"], [t.nav.texts, "#/texts"], [P.q || X.filters, ""]]) : ""}
      <h1>${esc(X.h1)}</h1>
      <form class="ask" role="search" id="tf" style="margin-block-start:var(--s5)"><label class="sr" for="tq">${esc(X.field)}</label>
        <input id="tq" type="search" dir="auto" enterkeyhint="search" placeholder="${esc(X.fieldPh)}" value="${esc(P.q || "")}" minlength="2"><button class="btn" type="submit">${esc(t.search)}</button></form>
      <p class="hint">${esc(F(X.example))}</p>${enNote()}`, `<div id="texts-aside"></div>${any ? "" : `<p class="chat-line"><a class="go" href="#/sources">${esc(t.nav2.sources)}</a></p>`}`, "texts-head")}<div id="tbody">${placeholder(4)}</div>`;
  $("#tf").onsubmit = (e) => { e.preventDefault(); const v = $("#tq").value.trim(); const n = new URLSearchParams(P); if (v) n.set("q", v); else n.delete("q"); go(`/texts?${n}`); };
  try { facets = facets || (await api("/api/acts/facets")); } catch (err) { return errorBox($("#tbody"), () => viewTexts(q), err); }
  const st = await getStats().catch(() => null);
  if (!any) return textsLanding(st);
  const qs = new URLSearchParams({ ...P, sort: P.sort || (P.q ? "rel" : "new"), limit: "30", ui: S.lang });
  const body = $("#tbody");
  body.innerHTML = `<div class="wrap" style="padding-block:var(--s6) var(--s8)"><div class="filter-layout">
      <form class="filters" id="filters" aria-labelledby="fh"><h2 id="fh">${esc(X.filters)}</h2>
        <div class="field"><label for="f-type">${esc(X.type)}</label><select id="f-type" name="type"><option value="">${esc(X.any)}</option>${TYPE_ORDER.map((k) => `<option value="${k}" ${P.type === k ? "selected" : ""}>${esc(X.typesPl[k])}</option>`).join("")}</select></div>
        <fieldset class="field" style="border:0;padding:0;margin:0"><legend style="font-size:var(--t-sm);font-weight:500">${esc(X.period)}</legend><div class="yrs">
          <div class="field"><label for="f-from" class="small">${esc(X.from)}</label><input id="f-from" name="from" type="number" inputmode="numeric" min="1959" max="2100" value="${esc(P.from || "")}" dir="ltr"></div>
          <div class="field"><label for="f-to" class="small">${esc(X.to)}</label><input id="f-to" name="to" type="number" inputmode="numeric" min="1959" max="2100" value="${esc(P.to || "")}" dir="ltr"></div></div></fieldset>
        <div class="field"><label for="f-sector">${esc(X.sector)}</label><select id="f-sector" name="sector"><option value="">${esc(X.any)}</option>${Object.keys(facets.sectors).sort((a, b) => sectorLabel(a).localeCompare(sectorLabel(b), S.lang)).map((s) => `<option value="${esc(s)}" ${P.sector === s ? "selected" : ""}>${esc(sectorLabel(s))}</option>`).join("")}</select></div>
        <div class="field"><label for="f-ed">${esc(X.edition)}</label><select id="f-ed" name="edition"><option value="">${esc(X.any)}</option><option value="ar" ${P.edition === "ar" ? "selected" : ""}>${esc(t.ar)}</option><option value="fr" ${P.edition === "fr" ? "selected" : ""}>${esc(t.fr)}</option></select></div>
        <div class="row"><button class="btn small" type="submit">${esc(X.apply)}</button><a class="go small" href="#/texts${P.q ? "?q=" + encodeURIComponent(P.q) : ""}">${esc(X.clear)}</a></div>
        <p class="note">${esc(F(X.noStatusFilter))}</p>
      </form>
      <div><div class="res-head"><p id="count" role="status"></p>
        <button type="button" class="btn quiet small filter-toggle" id="ftog" aria-expanded="false" aria-controls="filters">${esc(X.filters)}${["type", "from", "to", "sector", "edition"].filter((k) => P[k]).length ? ` (${["type", "from", "to", "sector", "edition"].filter((k) => P[k]).length})` : ""}</button>
        <div class="field" style="grid-auto-flow:column;align-items:center;gap:.5rem"><label for="f-sort">${esc(X.sort)}</label><select id="f-sort">${(P.q ? ["rel", "new", "old"] : ["new", "old"]).map((k) => `<option value="${k}" ${qs.get("sort") === k ? "selected" : ""}>${esc(X.sorts[k])}</option>`).join("")}</select></div></div>
        ${swapped ? `<p class="note-swap" role="status">${esc(F(X.swapped))}</p>` : ""}
        <ul class="results" id="res"></ul><p><button type="button" class="btn quiet" id="tmore" hidden>${esc(X.more)}</button></p></div>
    </div></div>`;
  $("#filters").onsubmit = (e) => {
    e.preventDefault();
    const n = new URLSearchParams(); if (P.q) n.set("q", P.q);
    for (const [k, v] of new FormData(e.currentTarget)) if (String(v).trim()) n.set(k, String(v).trim());
    if (P.sort) n.set("sort", P.sort);
    go(`/texts?${n}`);
  };
  $("#f-sort").onchange = (e) => { const n = new URLSearchParams(P); n.set("sort", e.target.value); go(`/texts?${n}`); };
  $("#ftog").onclick = (e) => { const on = !$("#filters").classList.contains("on"); $("#filters").classList.toggle("on", on); e.currentTarget.setAttribute("aria-expanded", String(on)); };
  let offset = 0;
  const load = async () => {
    qs.set("offset", String(offset));
    let r, total;
    try {
      let resp; try { resp = await fetch(`/api/acts?${qs}`); } catch { const e = new Error("network"); e.network = true; throw e; }
      if (!resp.ok) { const e = new Error(resp.status); e.status = resp.status; throw e; }
      total = +resp.headers.get("X-Total-Count") || 0; r = await resp.json();
    } catch (err) { return errorBox($("#tbody"), () => viewTexts(q), err); }
    if (!$("#res")) return;
    $("#count").textContent = total ? X.count(N(total), total) : "";
    if (!total && !offset) { $("#res").innerHTML = `<li><p>${esc(F(X.empty))}</p></li>`; }
    const ex = r.filter((a) => a.exact), rest = r.filter((a) => !a.exact);
    let html = "";
    if (ex.length && !offset) html += `<li class="res-h"><h2>${esc(X.exactH)}</h2></li>` + ex.map(resultRow).join("") + (rest.length ? `<li class="res-h"><h2>${esc(X.otherH)}</h2></li>` : "");
    else html += ex.map(resultRow).join("");
    $("#res").insertAdjacentHTML("beforeend", html + rest.map(resultRow).join(""));
    offset += r.length;
    $("#tmore").hidden = offset >= total || !r.length;
  };
  $("#tmore").onclick = load;
  await load();
}
function resultRow(a) {
  const t = T();
  const name = a.year ? AN(a.type, a.number, a.year) : `${typeName(a.type, S.lang)} (${t.texts.noNumber})`;
  return `<li${a.exact ? ' class="exact"' : ""}><div class="nm"><a href="${actHref(a.act_id)}">${esc(name)}${a.date ? esc(` ${t.act.onWord} ${D(a.date)}`) : ""}</a><span class="ed">${esc(a.edition === "ar" ? t.ar : t.fr)}</span></div>
    ${a.title ? lawHTML(a.title, "p", "ttl") : ""}
    <span class="meta">${esc(F(t.published(I(a.issue || issueOf(a.file)), a.pub_date ? D(a.pub_date) : "")))}</span></li>`;
}
function textsLanding(st) {
  const t = T(), X = t.texts;
  const dec = st ? st.texts_by_decade.map((r) => [r.decade, (r.laws || 0) + (r.decrees || 0) + (r.orders || 0) + (r.decisions || 0)]) : [];
  const aside = $("#texts-aside");
  if (aside) aside.innerHTML = `<div class="browse browse-aside"><h2 class="ph-h">${esc(X.byType)}</h2><ul>${TYPE_ORDER.filter((k) => facets.types[k]).map((k) => `<li><a href="#/texts?type=${encodeURIComponent(k)}">${esc(X.typesPl[k])}<b>${esc(N(facets.types[k]))}</b></a></li>`).join("")}</ul>
    <p class="aside-go"><a class="go" href="#/categories">${esc(t.v3.subjAll)}</a><a class="go" href="#/institutions">${esc(t.v3.dirGo)}</a></p></div>`;
  $("#tbody").innerHTML = `<section class="band" id="browse"><div class="wrap browse browse-2">
      <div><h2>${esc(X.byDecade)}</h2><ul>${dec.map(([d]) => `<li><a href="#/texts?from=${d}&to=${d + 9}"><span class="num">${esc(X.decade(d))}</span></a></li>`).join("")}</ul>
        <h2 style="margin-block-start:var(--s6)">${esc(X.codes)}</h2><p class="small muted">${esc(F(X.codesP))}</p><p><a class="go" href="#/texts?q=code&type=loi">${esc(X.typesPl.loi)}</a> · <a class="go" href="#/texts?q=code&type=ordonnance">${esc(X.typesPl.ordonnance)}</a></p></div>
      <div id="subj-col"></div>
      <div><h2>${esc(X.bySubject)}</h2><ul class="cols-2">${Object.entries(facets.sectors).sort((a, b) => b[1] - a[1]).map(([s, n]) => `<li><a href="#/texts?sector=${encodeURIComponent(s)}">${esc(sectorLabel(s))}<b>${esc(N(n))}</b></a></li>`).join("")}</ul><p class="note">${esc(F(X.bySubjectNote))}</p></div>
    </div></section>`;
  fillSubjects();
}

async function fillSubjects() {
  const t = T(), V = t.v3;
  let c; try { c = await api("/api/categories"); } catch { return; }
  const col = $("#subj-col"); if (!col) return;
  const L = S.lang === "ar" ? "ar" : S.lang === "fr" ? "fr" : "en";
  col.innerHTML = `<h2>${esc(V.subjH)}</h2><ul>${[...c.domains].sort((a, b) => b.main - a.main).map((d) => `<li><a href="#/categories/${encodeURIComponent(d.id)}?edition=both">${esc(d.label[L] || d.id)}<b>${esc(N(d.main))}</b></a></li>`).join("")}</ul><p class="note">${esc(F(V.subjNote))}</p>`;
}

function citation(c, lang) {
  const L = STR[lang], name = actNameIn(c, lang).replace(/[⁦⁩⁠]/g, "");
  const dp = c.date ? (lang === "ar" ? ` بتاريخ ${fmtDateIn(c.date, lang)}` : ` du ${fmtDateIn(c.date, lang)}`) : "";
  const title = c.title ? (lang === "ar" ? " " + c.title : " " + c.title.charAt(0).toLowerCase() + c.title.slice(1)) : "";
  const src = L.source(c.issue || issueOf(c.file), c.pub_date ? fmtDateIn(c.pub_date, lang) : "", String(c.page), L.edWord[edLang(c.file)]);
  const text = `${name}${dp}${title}${lang === "ar" ? "، " : ", "}${src}.`;
  return lang === "fr" ? frFix(text) : text;
}
const actNameIn = (c, lang) => actName(c.type, c.number, c.year, lang);
const fmtDateIn = (iso, lang) => fmtDate(iso, lang);

const lateDate = (c) => !!(c.date && c.pub_date && (Date.parse(c.date) - Date.parse(c.pub_date)) / 864e5 > 31);
async function viewAct(aid, on) {
  const t = T();
  main.innerHTML = placeholder(8);
  let c;
  try { c = await api(`/api/act/${encodeURIComponent(aid)}${on ? "?on=" + encodeURIComponent(on) : ""}`); } catch (err) { return errorBox(main, () => viewAct(aid, on), err); }
  const A = t.act, name = AN(c.type, c.number, c.year);
  const datePart = c.date ? (S.lang === "ar" ? ` بتاريخ ${D(c.date)}` : S.lang === "fr" ? ` du ${D(c.date)}` : ` of ${D(c.date)}`) : "";
  const note = c.status === "presumed_in_force" ? A.presumed : c.status === "partly_repealed_contrary_provisions" ? A.partly : "";
  const src = { file: c.file, page: c.page, issue: c.issue, pub_date: c.pub_date };
  const ed = c.edition || edLang(c.file), twinEd = c.twin ? c.twin.split(":")[0] : "";
  const cite = citation(c, ed);
  const { groupLife } = await import("./viz/actLife.js");
  const groups = groupLife(c);
  const arts = c.articles || [];
  const maxNamed = Math.max(0, ...groups.flatMap((g) => [...g.arts.keys()]).map((x) => (/^\d+$/.test(x) ? +x : 0)));
  const maxRead = Math.max(0, ...arts.map((a) => (Number.isInteger(a.no) ? a.no : 0)));
  const back = S.lastQ ? [[A.backQ, `#/ask?q=${encodeURIComponent(S.lastQ)}`]] : [[t.crumbHome, "#/"]];
  main.innerHTML = `<div class="wrap"><div class="split"><div>
      <header class="act-head" style="padding-block:var(--s5) var(--s5)">
        ${crumbs([...back, [t.nav.texts, "#/texts"], [name, ""]])}
        <h1>${esc(name)}${esc(datePart)}</h1>
        ${c.title ? lawHTML(c.title, "p", "title") : ""}${titleEN(c)}
        <p class="src-line">${esc(F(sourceText(src)))}</p>
        ${edSwitch(c, ed, twinEd)}
        ${c.date_conflict ? `<p class="small warn-text" id="date-conflict">${esc(F(A.dateConflictNote(D(c.date_conflict.fr.date), D(c.date_conflict.ar.date))))}</p>`
          : !c.date ? `<p class="small muted">${esc(F(A.noDateNote))}</p>` : ""}
        ${lateDate(c) ? `<p class="small warn-text" id="late-date">${esc(F(A.lateDateNote(I(c.issue || issueOf(c.file)), D(c.pub_date))))}</p>` : ""}
        <div class="row">${statusChip(c.status, c.on)}<a class="small go" href="#/glossary#${c.status === "presumed_in_force" ? "presume" : c.status === "repealed" ? "abrogation" : c.status === "partly_repealed_contrary_provisions" ? "contraires" : "modification"}">${esc(F(t.glossLink))}</a></div>
        ${note ? `<p class="small muted">${esc(F(note))}</p>` : ""}
        <form class="date-ctl" id="onform" novalidate>${dateFields("on", c.on, A.statusAt)}<button class="btn quiet small" type="submit">${esc(A.see)}</button></form>
        <div class="row">
          <button type="button" class="btn small" data-page="${esc(c.file)}|${c.page}">${esc(t.seePage)}</button>
          <details class="cite-box"><summary class="btn quiet small">${esc(A.cite)}</summary><div class="slip"><b>${esc(A.citeTitle)}</b><p class="law-${ed}" lang="${ed}" dir="${ed === "ar" ? "rtl" : "ltr"}" id="cite-text">${ed === "ar" ? isoNums(esc(cite)) : esc(cite)}</p>
            <div class="row"><button type="button" class="btn quiet small" id="copy-cite">${esc(t.copy)}</button>${c.twin ? `<button type="button" class="btn quiet small" id="copy-cite-2">${esc(A.citeIn(t.edIn[twinEd]))}</button>` : ""}</div></div></details>
        </div>
        ${enNote()}
      </header>
      <div id="kcard"></div>
      <section class="section life" aria-labelledby="life-h"><h2 id="life-h">${esc(A.life)}</h2>
        <div id="life-viz"></div>
        <h3 style="font-size:var(--t-md);margin-block:var(--s5) 0">${esc(A.lifeEvents)}</h3>
        <ol class="events">${lifeRows(c, groups)}</ol>
      </section>
      ${arts.length ? `<section class="section" aria-label="${esc(A.articles(N(arts.length)))}"><details class="arts" ${arts.length <= 12 ? "open" : ""}><summary>${esc(A.articles(N(arts.length)))}</summary>
        ${maxNamed > maxRead && maxRead ? `<p class="small muted">${esc(F(A.artsNote(N(arts.length), N(maxNamed))))}</p>` : ""}
        <div class="art-tools"><div class="field"><label for="art-q">${esc(A.searchIn)}</label><input id="art-q" type="search" dir="auto"></div><p class="small muted" id="art-n" role="status" style="margin:0"></p></div>
        ${arts.length > 30 ? `<nav class="toc" aria-label="${esc(A.artRange)}">${chunks(arts, 50).map(([a, b]) => { const x = arts[a - 1].no, y = arts[b - 1].no; const num = Number.isInteger(x) && Number.isInteger(y) && y >= x; return `<button type="button" data-goto="${a}"><span class="num">${num ? (x === y ? x : `${x}–${y}`) : (a === b ? a : `${a}–${b}`)}</span></button>`; }).join("")}</nav>` : ""}
        <div id="arts">${arts.map((a, i) => { const l = textLang(a.text); const first = arts.findIndex((b) => b.no === a.no) === i && /^\d+$/.test(String(a.no)); return `<article class="art" id="${first ? `no-${a.no}` : `art-${i}`}" data-no="${esc(a.no)}" lang="${l}" dir="${l === "ar" ? "rtl" : "ltr"}"><b>${esc(a.label || t.article + " " + a.no)}</b>${lawHTML(artText(a), "p")}</article>`; }).join("")}</div>
      </details></section>` : ""}
      <section class="section" aria-label="${esc(A.tabs.amends)}">
        <div class="tablist" role="tablist">${[["amends", A.tabs.amends], ["cites", A.tabs.cites], ["citedBy", A.tabs.citedBy(N(c.graph && c.graph.cited_by > c.cited_by.length ? c.graph.cited_by : c.cited_by.length))]]
          .map(([k, l], i) => `<button type="button" role="tab" id="tab-${k}" aria-controls="tp-${k}" aria-selected="${i === 0}" tabindex="${i === 0 ? 0 : -1}">${esc(l)}</button>`).join("")}</div>
        <div role="tabpanel" id="tp-amends" aria-labelledby="tab-amends">${linkList(groups.map((g) => ({ act_id: g.ids.fr || g.ids.ar, type: g.type, number: g.number, year: g.year, date: g.date, title: g.titles[S.lang === "ar" ? "ar" : "fr"] || g.titles.fr || g.titles.ar, kind: g.main })))}</div>
        <div role="tabpanel" id="tp-cites" aria-labelledby="tab-cites" hidden>${linkList(c.based_on)}</div>
        <div role="tabpanel" id="tp-citedBy" aria-labelledby="tab-citedBy" hidden>${c.graph && c.graph.cited_by > c.cited_by.length && c.cited_by.length ? `<p class="small muted">${esc(F(t.citedShown(N(c.cited_by.length))))}</p>` : ""}${linkList(c.cited_by)}</div>
      </section>
      ${c.homonym_events.length ? `<details class="fold"><summary>${esc(A.sameNo)}</summary><p class="small muted">${esc(F(A.sameNoNote))}</p>${linkList(c.homonym_events.map((e) => { const [, ty, ny] = e.by.split("@")[0].split(":"); const [nu, yr] = (ny || "").split("-"); return { act_id: e.by, type: ty, number: nu, year: yr, date: e.date, title: e.by_title, kind: e.kind }; }))}</details>` : ""}
      <p style="padding-block:var(--s5)"><a class="go" href="${esc(mailtoHref(t.reportSubject(name.replace(/[⁦⁩⁠]/g, "")), location.href))}">${esc(A.report)}</a> · <a class="go" href="#/coverage#send">${esc(t.foot.how)}</a></p>
    </div>${paneHTML()}</div></div>`;
  wireCommon();
  showPane(c.file, c.page, src);
  api(`/api/card/${encodeURIComponent(c.act_id)}`).then((x) => { const slot = $("#kcard"); if (slot && x.card) slot.innerHTML = `<section class="section" aria-label="${esc(t.card.h)}">${cardHTML(x.card, c.act_id, true)}</section>`; }).catch(() => {});
  $("#onform").onsubmit = (e) => { e.preventDefault(); const v = readDate("on"); if (v) go(actHref(c.act_id, v).slice(1)); };
  $("#copy-cite").onclick = (e) => copyText(cite, e.currentTarget);
  const c2 = $("#copy-cite-2");
  if (c2) c2.onclick = async (e) => { const b = e.currentTarget; try { const tw = await api(`/api/act/${encodeURIComponent(c.twin)}`); copyText(citation(tw, twinEd), b); } catch (err) { b.textContent = errorText(err); } };
  const tabs = $$('[role="tab"]');
  const sel = (b) => { for (const x of tabs) { const on = x === b; x.setAttribute("aria-selected", String(on)); x.tabIndex = on ? 0 : -1; $("#" + x.getAttribute("aria-controls")).hidden = !on; } b.focus(); };
  for (const b of tabs) {
    b.onclick = () => sel(b);
    b.onkeydown = (e) => { const i = tabs.indexOf(b), rtl = S.T.dir === "rtl"; const d = { ArrowRight: rtl ? -1 : 1, ArrowLeft: rtl ? 1 : -1, Home: -99, End: 99 }[e.key]; if (d === undefined) return; e.preventDefault(); sel(tabs[Math.max(0, Math.min(tabs.length - 1, d === -99 ? 0 : d === 99 ? tabs.length - 1 : i + d))]); };
  }
  const q = $("#art-q");
  if (q) {
    q.oninput = () => {
      const v = q.value.trim().toLowerCase(); let n = 0;
      for (const el of $$("#arts .art")) { const hit = !v || el.textContent.toLowerCase().includes(v); el.hidden = !hit; n += hit; }
      $("#art-n").textContent = v ? A.artMatch(N(n), n) : "";
    };
    for (const b of $$(".toc [data-goto]")) b.onclick = () => { const el = $$("#arts .art")[+b.dataset.goto - 1]; if (el) { q.value = ""; q.oninput(); el.scrollIntoView({ block: "start" }); el.setAttribute("tabindex", "-1"); el.focus({ preventScroll: true }); } };
  }
  const { renderActLife } = await import("./viz/actLife.js");
  if ($("#life-viz")) renderActLife($("#life-viz"), c, { lang: S.lang, href: (id) => actHref(id), today: new Date().toISOString().slice(0, 10) });
}
const chunks = (arts, size) => { const out = []; for (let i = 0; i < arts.length; i += size) out.push([i + 1, Math.min(arts.length, i + size)]); return out; };
export function kindsLabel(g) {
  const t = T();
  return list([...g.kinds].map((k) => (k === "repeals_articles" ? t.evArts(N(g.repArts || 0), g.repArts || 0) : t.ev[k])), false);
}
function lifeRows(c, groups) {
  const t = T();
  const dated = (c.life || []).find((e) => e.kind === "dated"), pub = (c.life || []).find((e) => e.kind === "published");
  const rows = [];
  const pageBtn = (e) => (e && e.file ? `<button type="button" class="linkish small" data-page="${esc(e.file)}|${e.page}">${esc(t.seePage)}</button>` : "<span></span>");
  rows.push(dated && dated.date ? `<li><span class="when">${esc(D(dated.date))}</span><span class="what"><b>${esc(t.ev.dated)}</b></span><span></span></li>`
    : `<li><span class="when">–</span><span class="what"><b>${esc(t.ev.dated)}</b><span class="muted">${esc(S.lang === "fr" ? " : " : ": ")}${esc(t.noDate.toLowerCase())}</span></span><span></span></li>`);
  if (pub) rows.push(`<li><span class="when">${esc(pub.date ? D(pub.date) : t.noDate)}</span><span class="what"><b>${esc(F(t.evPublished(I(pub.issue || issueOf(pub.file)), "")))}</b></span>${pageBtn(pub)}</li>`);
  for (const g of groups) {
    const ev = (c.life || []).find((e) => !["published", "dated"].includes(e.kind) && e.by === (g.ids[S.lang === "ar" ? "ar" : "fr"] || g.ids.fr || g.ids.ar)) || (c.life || []).find((e) => e.by === (g.ids.fr || g.ids.ar));
    const arts = [...g.arts.keys()];
    const nums = arts.map((x) => (S.lang === "ar" ? `\u2066${x}\u2069` : x));
    rows.push(`<li><span class="when">${esc(D(g.date))}${g.dateSource === "issue" ? ` <small>(${esc(t.act.issueDate)})</small>` : ""}</span>
      <span class="what"><b>${esc(kindsLabel(g))}</b> ${esc(t.by)} <a href="${actHref(g.ids.fr || g.ids.ar)}">${esc(AN(g.type, g.number, g.year))}</a>${arts.length ? `<span class="muted"> · ${esc(arts.length > 6 ? t.act.nArticles(N(arts.length), arts.length) : artList(arts.map((no) => ({ no }))))}</span>` : ""}</span>
      ${pageBtn(ev)}</li>`);
  }
  rows.push(`<li><span class="when">${esc(t.today)}</span><span class="what">${statusChip(c.status, c.on)}</span><span></span></li>`);
  return rows.join("");
}
function linkList(L) {
  const t = T();
  if (!L.length) return `<p class="muted small" style="padding-block:var(--s3)">${esc(t.act.none)}</p>`;
  return `<ul class="links">${L.slice(0, 40).map((x) => `<li><a href="${actHref(x.act_id)}">${esc(AN(x.type, x.number, x.year))}</a>
    <span class="small">${esc(x.date ? D(x.date) : "")}${x.kind && t.ev[x.kind] ? (x.date ? " · " : "") + esc(t.ev[x.kind]) : ""}</span>
    ${x.title ? lawHTML(String(x.title).slice(0, 160), "span", "small") : ""}</li>`).join("")}</ul>`;
}

const dlg = $("#viewer");
dlg.addEventListener("click", (e) => { if (e.target.closest("[data-act=close]")) dlg.close(); });
dlg.addEventListener("close", () => {
  if (closingByRoute) { closingByRoute = false; return; }
  if (viewerFromApp && bgKey !== null) history.back();
  else { history.replaceState(null, "", "#/"); bgKey = null; lastKey = "/"; }
});
dlg.addEventListener("keydown", (e) => {
  if (e.target.closest("input, select, textarea") || e.altKey || e.ctrlKey || e.metaKey) return;
  const rtl = S.T.dir === "rtl";
  const step = { ArrowRight: rtl ? -1 : 1, ArrowLeft: rtl ? 1 : -1 }[e.key];
  if (step && !e.target.closest("[role=toolbar] button")) { const b = $(`#v-pager [data-step="${step}"]`); if (b && !b.disabled) { e.preventDefault(); b.click(); } return; }
  if (e.key === "+" || e.key === "=") { const b = $('#v-tools [data-z="1"]'); if (b && !b.disabled) { e.preventDefault(); b.click(); } }
  if (e.key === "-") { const b = $('#v-tools [data-z="-1"]'); if (b && !b.disabled) { e.preventDefault(); b.click(); } }
});
let vState = { f: null, p: 0, mode: "image", z: 1 };
async function openViewer(f, p, mode) {
  const t = T(), V = t.v;
  if (vState.f !== f || vState.p !== p) vState.z = 1;
  vState = { ...vState, f, p, mode: mode || vState.mode || "image" };
  $("#viewer-title").textContent = isGazette(f) ? F(sourceText({ file: f, page: p })) : "";
  if (!dlg.open) {
    $("#v-tools").innerHTML = ""; $("#v-pager").innerHTML = ""; $("#v-side").innerHTML = "";
    $("#v-body").innerHTML = `<div class="placeholder-page" role="status">${esc(V.loading)}</div>`;
    dlg.showModal();
  }
  let d;
  try { d = await api(`/api/page/${encodeURIComponent(f)}/${p}`); }
  catch (err) {
    if (vState.f !== f || vState.p !== p) return;
    const nf = err.status === 404, pages = err.body && err.body.pages;
    $("#viewer-title").textContent = nf ? V.nfTitle : F(sourceText({ file: f, page: p }));
    $("#v-tools").innerHTML = ""; $("#v-pager").innerHTML = ""; $("#v-side").innerHTML = "";
    $("#v-body").innerHTML = `<div class="v-msg wrap"><p role="alert">${esc(F(nf ? (pages ? V.noPage(N(pages), pages) : V.noFile) : errorText(err)))}</p>
      <p class="row"><button type="button" class="btn quiet" data-act="close">${esc(V.backTo)}</button>${nf && pages ? `<button type="button" class="btn quiet" data-goto-page="1">${esc(V.page1)}</button>` : ""}${!nf ? `<button type="button" class="btn quiet" data-retry>${esc(t.retry)}</button>` : ""}</p></div>`;
    $("#v-body").onclick = (e) => {
      if (e.target.closest("[data-goto-page]")) { history.replaceState(null, "", pageHref(f, 1)); openViewer(f, 1); }
      else if (e.target.closest("[data-retry]")) openViewer(f, p);
    };
    return;
  }
  if (vState.f !== f || vState.p !== p) return;
  $("#v-body").onclick = null;
  const title = F(sourceText({ file: f, page: p, issue: d.issue, pub_date: d.pub_date }));
  $("#viewer-title").textContent = title;
  const cite = `${title.replace(/[⁦⁩⁠]/g, "")}. ${location.href}`;
  const rtl = t.dir === "rtl";
  const paint = () => {
    const m = vState.mode, z = vState.z;
    $("#v-pager").innerHTML = `
      <button type="button" class="btn quiet small" data-step="-1" ${p <= 1 ? "disabled" : ""}><span aria-hidden="true">${rtl ? "→" : "←"}</span> <span class="lbl">${esc(V.prev)}</span></button>
      <span>${esc(V.pageOf(N(p), N(d.pages), d.pages))}</span>
      <button type="button" class="btn quiet small" data-step="1" ${p >= d.pages ? "disabled" : ""}><span class="lbl">${esc(V.next)}</span> <span aria-hidden="true">${rtl ? "←" : "→"}</span></button>`;
    $("#v-tools").setAttribute("aria-label", V.tools);
    $("#v-tools").innerHTML = `
      <button type="button" class="btn quiet small" data-m="image" aria-pressed="${m === "image"}">${esc(V.image)}</button>
      <button type="button" class="btn quiet small" data-m="text" aria-pressed="${m === "text"}">${esc(V.text)}</button>
      ${m === "image" ? `<span class="sep" aria-hidden="true"></span><span class="v-zoom"><button type="button" class="btn quiet small" data-z="-1" aria-label="${esc(V.zoomOut)}" ${z <= 1 ? "disabled" : ""}>−</button><button type="button" class="btn quiet small" data-z="0">${esc(V.fit)}</button><button type="button" class="btn quiet small" data-z="1" aria-label="${esc(V.zoomIn)}" ${z >= 3 ? "disabled" : ""}>+</button></span>` : ""}
      ${d.twins.length ? `<span class="sep" aria-hidden="true"></span><button type="button" class="btn quiet small" data-twin="${esc(d.twins[0].file)}|${d.twins[0].page}">${esc(V.other)}</button>` : ""}
      <span class="sep" aria-hidden="true"></span><button type="button" class="btn quiet small" data-copy="link">${esc(t.copyLink)}</button>
      <button type="button" class="btn quiet small" data-copy="cite">${esc(V.cite)}</button>`;
    const body = $("#v-body");
    body.classList.add("fitw");
    body.innerHTML = m === "image"
      ? `<img class="page" style="--z:${z}" src="${imgURL(f, p, Math.min(body.clientWidth || 960, 960) * z * (devicePixelRatio || 1) > 1050 ? 1800 : 1000)}" alt="${esc(title)}">`
      : `<div class="ocr law law-${edLang(f)}" lang="${edLang(f)}" dir="${edLang(f) === "ar" ? "rtl" : "ltr"}">${esc(d.text)}</div>`;
    $("#v-side").innerHTML = `
      <p class="v-src">${esc(title)}</p>
      <p class="small muted file-note">${esc(F(t.fileNote))}</p>
      ${!d.digits_reliable ? `<p class="digits">${esc(F(V.digits))}</p>` : ""}
      ${d.acts.length ? `<h2>${esc(V.onPage)}</h2><ul class="links">${d.acts.map((a) => `<li><a href="${actHref(a.act_id)}" data-close>${esc(AN(a.type, a.number, a.year))}</a><span class="small">${esc(a.date ? D(a.date) : "")}</span></li>`).join("")}</ul>` : ""}
      ${enNote()}
      <p><a class="go" href="${esc(mailtoHref(t.reportSubject(title.replace(/[⁦⁩⁠]/g, "")), location.href))}">${esc(V.report)}</a></p>`;
  };
  $("#v-tools").onclick = async (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.m) { vState.mode = b.dataset.m; paint(); $(`#v-tools [data-m="${vState.mode}"]`)?.focus(); }
    else if (b.dataset.z) { vState.z = b.dataset.z === "0" ? 1 : Math.min(3, Math.max(1, vState.z + (+b.dataset.z) * 0.5)); paint(); $(`#v-tools [data-z="${b.dataset.z}"]`)?.focus(); }
    else if (b.dataset.twin) { const [tf, tp] = b.dataset.twin.split("|"); history.replaceState(null, "", pageHref(tf, tp)); openViewer(tf, +tp); }
    else if (b.dataset.copy === "link") copyText(location.href, b);
    else if (b.dataset.copy === "cite") copyText(cite, b);
  };
  $("#v-pager").onclick = (e) => { const b = e.target.closest("[data-step]"); if (!b) return; const np = p + +b.dataset.step; history.replaceState(null, "", pageHref(f, np)); openViewer(f, np).then(() => $(`#v-pager [data-step="${b.dataset.step}"]`)?.focus()); };
  $("#v-side").onclick = (e) => { const a = e.target.closest("a[data-close]"); if (a) { e.preventDefault(); const href = a.getAttribute("href"); closeViewerByRoute(); bgKey = null; location.hash = href; } };
  paint();
  $("#v-body").scrollTop = 0;
}

function titleEN(c) {
  if (S.lang !== "en" || !c || !c.title_en) return "";
  const t = T();
  return `<p class="title" lang="en" dir="ltr">${esc(c.title_en)}</p><p class="small muted" lang="en" dir="ltr">${esc(t.titleEnNote || "")}</p>`;
}

let findings = null;
function markDiff(side, other, ed) {
  const text = String(side.heading_as_printed || side.text_as_printed || "");
  const date = String(side.date_as_printed || "");
  if (!side.date_iso && side.text_as_printed) {
    const nums = (x) => new Set((String(x || "").match(/\d[\d.,\u202f ]*\d|\d/g) || []).map((n) => n.replace(/[^\d]/g, "")));
    const o = nums(other.text_as_printed);
    let out = "", last = 0;
    for (const m of text.matchAll(/\d[\d.,\u202f ]*\d|\d/g)) { out += esc(text.slice(last, m.index)); const dg = m[0].replace(/[^\d]/g, ""); out += dg.length < 4 || o.has(dg) ? esc(m[0]) : `<mark>${esc(m[0])}</mark>`; last = m.index + m[0].length; }
    return out + esc(text.slice(last));
  }
  const [y1, m1, d1] = String(side.date_iso || "").split("-"), [y2, m2, d2] = String(other.date_iso || "").split("-");
  const diff = { d: d1 !== d2, m: m1 !== m2, y: y1 !== y2 };
  const markDate = (s) => esc(s).split(/(\s+)/).map((tok) => {
    if (/^\d{4}$/.test(tok)) return diff.y ? `<mark>${tok}</mark>` : tok;
    if (/^\d{1,2}(er)?$/.test(tok)) return diff.d ? `<mark>${tok}</mark>` : tok;
    if (/^[^\d\s]{3,}$/.test(tok)) return diff.m ? `<mark>${tok}</mark>` : tok;
    return tok;
  }).join("");
  if (date && text.includes(date)) { const i = text.indexOf(date); return esc(text.slice(0, i)) + markDate(date) + esc(text.slice(i + date.length)); }
  return esc(text) + (date ? ` (${markDate(date)})` : "");
}
function cropImg(f, ed) {
  const c = f.crops && f.crops[ed];
  if (!c || !c.img) return "";
  const t = T();
  return `<img class="proof-crop" src="${esc(c.img)}" alt="${esc(t.err.cropAlt(ed === "fr" ? t.fr : t.ar))}" loading="lazy" decoding="async"><span class="small muted" lang="${S.lang}" dir="${t.dir}">${esc(t.err.crop)}</span>`;
}
export function findingPair(f) {
  const t = T();
  if (f.page && !f.fr && !f.ar) {
    const ed = edLang(f.page.file), oed = ed === "fr" ? "ar" : "fr", o = f.other_edition || {}, E = t.err;
    const one = (x, e, extra = "") => `<figure lang="${e}" dir="${e === "ar" ? "rtl" : "ltr"}"><figcaption lang="${S.lang}" dir="${t.dir}">${esc(t[e])}${esc(t.comma)}${esc(t.asPrinted)}</figcaption>
      <p class="law-${e}">${e === "ar" ? isoNums(esc(x.text_as_printed || "")) : esc(x.text_as_printed || "")}</p>${x === f.page ? cropImg(f, e) : ""}${extra}
      ${x.file && x.page ? `<button type="button" class="linkish small" lang="${S.lang}" dir="${t.dir}" data-page="${esc(x.file)}|${x.page}">${esc(t.seePage)}</button><span class="small muted" lang="${S.lang}" dir="${t.dir}">${esc(t.pageOfFile(N(x.page)))}${x.printed_page ? esc(`${t.comma}${t.err2.printed(N(x.printed_page))}`) : ""}</span>` : ""}</figure>`;
    const gives = o.gives ? E.other(o.gives) : "";
    const a = one(f.page, ed), b = o.checked && o.text_as_printed ? one(o, oed, gives ? `<p class="small ui" lang="${S.lang}" dir="${t.dir}">${esc(gives)}</p>` : "")
      : `<figure class="none" lang="${S.lang}" dir="${t.dir}"><figcaption>${esc(t[oed])}</figcaption><p class="small">${esc(o.checked ? gives || t.err2.notFound : t.err2.notChecked)}</p></figure>`;
    const [L, Rt] = ed === "fr" ? [a, b] : [b, a];
    return `<div class="pair" dir="ltr">${L}<span class="seam" aria-hidden="true"></span>${Rt}</div>`;
  }
  const side = (x, o, ed) => x && x.found ? `<figure lang="${ed}" dir="${ed === "ar" ? "rtl" : "ltr"}"><figcaption lang="${S.lang}" dir="${t.dir}">${esc(ed === "fr" ? t.fr : t.ar)}${esc(t.comma)}${esc(t.asPrinted)}</figcaption>
      <p class="law-${ed}">${ed === "ar" ? isoNums(markDiff(x, o || {}, ed)) : markDiff(x, o || {}, ed)}</p>${cropImg(f, ed)}${x.title_as_printed ? `<p class="law-${ed} small muted">${esc(String(x.title_as_printed).slice(0, 160))}</p>` : ""}
      <button type="button" class="linkish small" lang="${S.lang}" dir="${t.dir}" data-page="${esc(x.file)}|${x.page}">${esc(t.seePage)}</button><span class="small muted" lang="${S.lang}" dir="${t.dir}">${esc(t.pageOfFile(N(x.page)))}${x.printed_page ? esc(`${t.comma}${t.err2.printed(N(x.printed_page))}`) : ""}</span></figure>` : "";
  return `<div class="pair" dir="ltr">${side(f.fr, f.ar, "fr")}<span class="seam" aria-hidden="true"></span>${side(f.ar, f.fr, "ar")}</div>`;
}
const daysBetween = (a, b) => { try { return Math.round(Math.abs((new Date(a) - new Date(b)) / 864e5)); } catch { return null; } };
export function findingName(subject) {
  const t = T(), s = String(subject || "");
  const m = /^(\S+) ([^\s(]+)/.exec(s);
  if (!m) return { name: s, title: "" };
  const [a = "", b = ""] = m[2].split("-").map((x) => x.replace(/\D/g, ""));
  const isY = (x) => /^(19|20)\d\d$/.test(x);
  const [nu, yr] = isY(a) && !isY(b) ? [b, a] : [a, b];
  const tail = s.includes(")") ? s.slice(s.lastIndexOf(")")) : s;
  const art = /, article ([^,\s]+)/.exec(tail);
  const title = (/\((.*)\)/.exec(s) || [])[1] || "";
  return { name: AN(m[1], nu, yr) + (art ? `${t.comma}${t.article.toLowerCase()} ${I(art[1])}` : ""), title: title.replace(/\s*\[\.\.\.\]\s*$/, " …").replace(/\s*\[\.\.\.\]/g, " …") };
}
function findingBlock(f, i) {
  const t = T(), E = t.err;
  const days = f.fr && f.ar && f.fr.date_iso && f.ar.date_iso ? daysBetween(f.fr.date_iso, f.ar.date_iso) : null;
  const { name, title } = findingName(f.subject);
  const tl = textLang(title);
  return `<article class="finding" id="f-${i}"><h3>${esc(name)}</h3>${f.page && !f.fr && !f.ar && title ? `<p class="ttl" lang="${tl}" dir="${tl === "ar" ? "rtl" : "ltr"}">${esc(title)}</p>` : ""}<p class="kind-l">${esc(E.kind[f.kind] || vizKind(f.kind))}${f.pattern && E.pattern && E.pattern[f.pattern] ? esc(`${t.comma}${E.pattern[f.pattern]}`) : ""}</p>
    ${findingPair(f)}
    <p class="meta">${days != null ? esc(E.diff(N(days), days)) + ". " : ""}${esc(f.readings && f.readings.n >= 3 ? E.verified3 : E.verified)}</p></article>`;
}
async function viewErrors(k) {
  const t = T(), E = t.err;
  main.innerHTML = placeholder(8);
  let st;
  try { [findings, st] = await Promise.all([findings || api("/api/findings"), getStats()]); } catch (err) { return errorBox(main, () => viewErrors(k), err); }
  const C1 = findings.filter((f) => ["C1_fr_ar_date", "C3_fr_ar_amount"].includes(f.check) || f.kind === "same_sentence_words_digits_differ");
  const F0 = st.findings || {}, kc = {};
  for (const f of C1) kc[f.kind] = (kc[f.kind] || 0) + 1;
  const F_ = { ...F0, confirmed: C1.length, kinds: kc, unclear: Math.max(0, (F0.checked || 0) - C1.length - (F0.rejected || 0)) };
  const kinds = [...new Set(C1.map((f) => f.kind))].sort((a, b) => C1.filter((f) => f.kind === b).length - C1.filter((f) => f.kind === a).length);
  const L = k ? C1.filter((f) => f.kind === k) : C1;
  const PAGE = isPhone() ? 10 : 40;
  main.innerHTML = `${pageHead(`${crumbs([[t.crumbHome, "#/"], [t.nav.errors, ""]])}
      <h1>${esc(E.h1)}</h1>
      <p class="lede">${esc(F(E.lede(N(F_.checked), N(F_.confirmed), N(F_.rejected), N(F_.unclear))))}</p>`, `<p class="intro">${esc(F(E.why))}</p>`)}
    <section class="band"><div class="wrap" id="err-viz"></div></section>
    <section class="band" id="list"><div class="wrap">
      <h2>${esc(E.listH)}</h2>
      <nav class="seg" aria-label="${esc(E.listH)}">
        <a href="#/errors" ${!k ? 'aria-current="true"' : ""}>${esc(E.all)} (${esc(N(C1.length))})</a>
        ${kinds.map((kk) => `<a href="#/errors?k=${kk}" ${k === kk ? 'aria-current="true"' : ""}>${esc(E.kind[kk] || vizKind(kk))} (${esc(N(C1.filter((f) => f.kind === kk).length))})</a>`).join("")}
      </nav>
      <div id="flist">${L.slice(0, PAGE).map(findingBlock).join("")}</div>
      ${L.length > PAGE ? `<p style="margin-block-start:var(--s5)"><button type="button" class="btn quiet" id="more-f">${esc(E.more(N(L.length - PAGE)))}</button></p>` : ""}
    </div></section>
    <section class="band band-nila"><div class="wrap"><p style="max-inline-size:44rem;color:var(--on-nila)">${esc(F(E.sgg))}</p>
      <p class="row"><button type="button" class="btn on-nila" id="csv">${esc(E.download)}</button><span>${esc(E.write)}${S.lang === "fr" ? " :" : ":"} ${mailHTML()}</span></p></div></section>
    ${nextLinks([[t.ex.decrees, "#/explore#decrees"], [t.ex.cover, "#/coverage"], [t.foot.inst, "#/for-institutions"], [t.foot.method, "#/method#errors"]], t.ex.next)}`;
  wireCommon();
  const more = $("#more-f"); if (more) more.onclick = () => { $("#flist").insertAdjacentHTML("beforeend", L.slice(PAGE).map((f, i) => findingBlock(f, i + PAGE)).join("")); more.parentElement.remove(); $(`#f-${PAGE}`)?.querySelector("button, a")?.focus(); };
  $("#csv").onclick = () => {
    const cols = ["subject", "kind", "pattern", "finding", "ar_heading_as_printed", "ar_date_iso", "ar_file", "ar_page_of_file", "ar_printed_page", "fr_heading_as_printed", "fr_date_iso", "fr_file", "fr_page_of_file", "fr_printed_page", "ar_text_as_printed", "fr_text_as_printed", "one_edition_text_as_printed", "one_edition_file", "one_edition_page_of_file", "one_edition_printed_page", "other_edition_checked", "other_edition_gives"];
    const cell = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const rows = C1.map((f) => [f.subject, f.kind, f.pattern, f.finding, f.ar?.heading_as_printed, f.ar?.date_iso, f.ar?.file, f.ar?.page, f.ar?.printed_page, f.fr?.heading_as_printed, f.fr?.date_iso, f.fr?.file, f.fr?.page, f.fr?.printed_page, f.ar?.text_as_printed, f.fr?.text_as_printed, f.page?.text_as_printed, f.page?.file, f.page?.page, f.page?.printed_page, f.other_edition ? (f.other_edition.checked ? "yes" : "no") : "", f.other_edition?.gives].map(cell).join(","));
    const blob = new Blob(["﻿" + [cols.join(","), ...rows].join("\r\n")], { type: "text/csv;charset=utf-8" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = "sanad-erreurs-journal-officiel.csv"; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  };
  const part = {}, byYear = new Map();
  for (const f of C1.filter((x) => x.check === "C1_fr_ar_date")) { const m = /\(([^)]+)\)\s*$/.exec(f.finding || ""); const p = m ? m[1] : "not stated"; part[p] = (part[p] || 0) + 1; const y = /-(\d{4})$/.exec(f.subject || ""); if (y) byYear.set(+y[1], (byYear.get(+y[1]) || 0) + 1); }
  const ar0 = st.coverage?.ar?.per_year?.[0]?.year;
  const { renderErrors } = await import("./viz/errors.js");
  const { lift } = await import("./explore.js");
  if ($("#err-viz")) renderErrors($("#err-viz"), { findings: F_, detail: { date_part: part, by_year: [...byYear].map(([year, cases]) => ({ year, cases })), y0: ar0, y1: +st.totals.last_year } }, { lang: S.lang, t: vizT(st) });
  if ($("#err-viz")) lift($("#err-viz"));
}


const artNo = (label) => { const s_ = String(label || ""); if (/premier|1er|الأول/i.test(s_)) return 1; const m = /(\d+)/.exec(s_); return m ? +m[1] : null; };
const vizKind = (k) => k;
export function cardHTML(c, actId, open = true) {
  const t = T(), K = t.card;
  const want = S.lang === "ar" ? "ar" : "fr", sum = c.summary[want] || c.summary.fr || c.summary.ar || "";
  const law = (x) => { const l = textLang(x); return `lang="${l}" dir="${l === "ar" ? "rtl" : "ltr"}"`; };
  const link = (a) => { const n = artNo(a); return a ? (n ? `<a class="small go" href="${actHref(actId)}#no-${n}">${esc(K.toArt)} ${esc(I(n))}</a>` : `<span class="small muted">${esc(a)}</span>`) : ""; };
  const block = (h, L, max = 6) => (L && L.length ? `<h3>${esc(h)}</h3><ul class="card-l">${L.slice(0, max).map((x) => `<li><p ${law(x.text)}>${esc(textLang(x.text) === "fr" ? frFix(x.text) : x.text)}</p>${link(x.article)}</li>`).join("")}</ul>` : "");
  const frNote = S.lang !== "fr" && (c.key_rules || []).length ? `<p class="small muted">${esc(S.lang === "ar" ? K.frOnly : K.frOnly)}</p>` : "";
  return `<details class="kcard"${open ? " open" : ""}><summary>${esc(K.hShort)}</summary>
    <p class="ai-label">${esc(F(K.label(I(c.model_name || c.model))))}</p>
    ${c.truncated ? `<p class="small warn-text">${esc(F(K.truncated))}</p>` : ""}
    <p class="k-sum" ${law(sum)}>${esc(textLang(sum) === "fr" ? frFix(sum) : sum)}</p>
    ${c.applies_to ? `<p class="small"><b>${esc(K.appliesTo)}</b>${esc(S.lang === "fr" ? " : " : ": ")}<span ${law(c.applies_to)}>${esc(c.applies_to)}</span></p>` : ""}
    ${frNote}${block(K.rules, c.key_rules)}${block(K.deadlines, c.deadlines, 4)}${block(K.penalties, c.penalties, 4)}${c.entry_into_force ? block(K.entry, [c.entry_into_force], 1) : ""}
  </details>`;
}
function otherSourcesHTML(L) {
  const t = T(), X = t.src, want = S.lang === "ar" ? "ar" : "fr";
  return `<section class="other-src" aria-labelledby="osrc-h"><h2 id="osrc-h">${esc(X.inAnswerH)}</h2><p class="small muted">${esc(F(X.inAnswerNote))}</p>
    <ul>${L.map((r) => { const sm = r[`summary_${want}`] || r.summary_fr || r.summary_ar || ""; const l = textLang(r.title || ""); const sl = textLang(sm);
      return `<li><p class="o-meta">${esc(X.kind1[r.doc_kind] || X.kind1.other)}${esc(t.comma)}${esc(X.sources[r.source] || r.source)}${r.date ? esc(t.comma + D(r.date)) : ""}</p>
        <p class="o-title" lang="${l}" dir="${l === "ar" ? "rtl" : "ltr"}"><a href="#/source/${r.doc_id}">${esc(r.title || X.kind1[r.doc_kind] || "")}</a></p>
        <p class="o-sum small" lang="${sl}" dir="${sl === "ar" ? "rtl" : "ltr"}">${esc((sm.length > 320 ? sm.slice(0, 320).replace(/\s+\S*$/, "") + " …" : sm))}</p></li>`; }).join("")}</ul></section>`;
}
function edSwitch(c, ed, twinEd) {
  const t = T();
  const cell = (e) => {
    if (e === ed) return `<span class="ed-cell here" aria-current="page"><b>${esc(t[e])}</b></span>`;
    if (c.twin && twinEd === e) return `<a class="ed-cell" href="${actHref(c.twin, c.on)}" lang="${S.lang}">${esc(t[e])}</a>`;
    return `<span class="ed-cell none">${esc(t.edMissing(t[e]))}</span>`;
  };
  return `<nav class="ed-switch" dir="ltr" aria-label="${esc(t.edSwitch)}">${cell("fr")}<span class="seam" aria-hidden="true"></span>${cell("ar")}</nav>`;
}

async function start() {
  renderChrome();
  getStats().then(() => renderChrome()).catch(() => {});
  getLandmarks().then(() => renderFooter()).catch(() => {});
  await route();
}
start();
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
