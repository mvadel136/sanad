import "./i18n4.js";
import { esc, typeName, issueOf } from "./fmt.js";
import { S, $, F, N, I, D, AN, api, actHref, crumbs, pageHead, errorBox, placeholder, lawHTML, getStats, copyText, nextLinks, errorText, statusChip } from "./core.js";
const WIDE = matchMedia("(min-width: 64rem)");
WIDE.addEventListener("change", (e) => { const d = document.querySelector("details.cd-more"); if (d) d.open = e.matches; });

export const TYPE_ORDER = ["loi", "ordonnance", "décret", "arrêté", "décision", "circulaire", "délibération"];
export const PAGE = 30;
const L = (o) => (o && (o[S.lang] || o.fr)) || "";

export function cssOnce() {
  const href = "catdir.css";
  let l = document.querySelector(`link[rel="stylesheet"][href="${href}"]`);
  if (l && l.sheet) return Promise.resolve();
  if (!l) { l = document.createElement("link"); l.rel = "stylesheet"; l.href = href; document.head.append(l); }
  return new Promise((ok) => { l.addEventListener("load", ok, { once: true }); l.addEventListener("error", ok, { once: true }); setTimeout(ok, 3000); });
}

export async function fetchList(url) {
  let r;
  try { r = await fetch(url); } catch { const e = new Error("network " + url); e.network = true; throw e; }
  if (!r.ok) { const e = new Error(r.status + " " + url); e.status = r.status; throw e; }
  return { total: +r.headers.get("X-Total-Count") || 0, rows: await r.json() };
}

let active = 0;
const waiting = [], COUNTS = new Map();
const pump = () => { while (active < 6 && waiting.length) waiting.shift()(); };
function slot(fn, live) {
  return new Promise((ok, ko) => {
    const run = () => {
      if (live && !live()) { ko(Object.assign(new Error("stale"), { stale: true })); return; }
      active++;
      fn().then(ok, ko).finally(() => { active--; pump(); });
    };
    waiting.push(run); pump();
  });
}
export function countOf(url, live) {
  if (!COUNTS.has(url)) {
    const p = slot(() => fetchList(url).then((x) => x.total), live);
    p.catch(() => COUNTS.delete(url));
    COUNTS.set(url, p);
  }
  return COUNTS.get(url);
}

let CAT = null;
function getCats() {
  if (!CAT) CAT = api("/api/categories").catch((e) => { CAT = null; throw e; });
  return CAT;
}

export function actRow(a) {
  const t = S.T, V = t.v4;
  const name = a.year ? AN(a.type, a.number, a.year) : `${typeName(a.type, S.lang)} (${t.texts.noNumber})`;
  const iss = a.issue || issueOf(a.file);
  const meta = iss ? (a.page ? V.pub(I(iss), N(a.page)) : t.published(I(iss), "")) : a.page ? V.noIssue(N(a.page)) : "";
  return `<li><div class="nm"><a href="${actHref(a.act_id)}">${esc(name)}${a.date ? esc(` ${t.act.onWord} ${D(a.date)}`) : ""}</a><span class="ed">${esc(a.edition === "ar" ? t.ar : t.fr)}</span>${a.status ? statusChip(a.status, null) : ""}</div>
    ${a.title ? lawHTML(a.title, "p", "ttl") : ""}${meta ? `<span class="meta">${esc(F(meta))}</span>` : ""}</li>`;
}

const decades = (cats) => [...new Set(cats.domains.flatMap((d) => Object.keys(d.by_decade || {})))].map(Number).sort((a, b) => a - b);
const colon = () => (S.lang === "fr" ? " : " : ": ");

function spark(byDec, decs) {
  const vals = decs.map((d) => +(byDec[d] || 0)), mx = Math.max(1, ...vals), H = 28, bw = 8;
  return `<svg class="cd-spark" viewBox="0 0 ${decs.length * bw} ${H}" preserveAspectRatio="none" aria-hidden="true" focusable="false">${vals.map((v, i) => {
    const h = v ? Math.max(1.5, (v / mx) * H) : 0;
    return `<rect x="${i * bw + 1}" y="${(H - h).toFixed(1)}" width="${bw - 2}" height="${h.toFixed(1)}"/>`;
  }).join("")}</svg>`;
}

export async function renderCategories(main, q) {
  main.innerHTML = placeholder(6);
  let cats;
  try { [cats] = await Promise.all([getCats(), cssOnce()]); } catch (err) { return errorBox(main, () => renderCategories(main, q), err); }
  const t = S.T, V = t.v4, decs = decades(cats);
  const sumMain = cats.domains.reduce((s, d) => s + (+d.main || 0), 0);
  const withK = cats.kinds.reduce((s, k) => s + (+k.acts || 0), 0);
  const src = cats.domain_source || {};
  const d0 = V.decade(decs[0]), d1 = V.decade(decs[decs.length - 1]);
  const tile = (d) => {
    const sec = Math.max(0, d.acts - d.main);
    return `<li class="cd-dom" data-domain="${esc(d.id)}">
      <h3><a href="#/categories/${encodeURIComponent(d.id)}">${esc(L(d.label))}</a></h3>
      <p class="cd-main"><b class="cd-n">${esc(N(d.main))}</b> <span>${esc(F(V.mainLbl(d.main)))}</span></p>
      <p class="cd-sec">${esc(F(V.secLine(N(sec), sec)))}</p>
      ${d.by_status_main ? `<p class="cd-st">${esc(F(V.stLine(N(d.by_status_main.presumed_in_force || 0), N((d.by_status_main.amended || 0) + (d.by_status_main.partly_repealed_contrary_provisions || 0) + (d.by_status_main.repealed || 0)))))}</p>` : ""}
      <div class="cd-foot">${d.reference ? `<bdi class="cd-ref" dir="ltr">${esc(d.reference)}</bdi>` : "<span></span>"}
        <span class="cd-sp">${spark(d.by_decade || {}, decs)}<span class="cd-yr" dir="ltr" aria-hidden="true"><span>${esc(String(decs[0]))}</span><span>${esc(String(decs[decs.length - 1]))}</span></span></span></div>
    </li>`;
  };
  const table = `<details class="viz-table cd-twin"><summary>${esc(V.tableSum)}</summary>
    <div class="cd-scroll" role="region" tabindex="0" aria-labelledby="cd-tcap"><table><caption id="cd-tcap">${esc(F(V.tableCap))}</caption>
      <thead><tr><th scope="col">${esc(V.colDom)}</th><th scope="col" class="num">${esc(V.colMain)}</th><th scope="col" class="num">${esc(V.colAll)}</th>${decs.map((d) => `<th scope="col" class="num">${esc(V.decade(d))}</th>`).join("")}</tr></thead>
      <tbody>${cats.domains.map((d) => `<tr><th scope="row"><a href="#/categories/${encodeURIComponent(d.id)}">${esc(L(d.label))}</a></th><td class="num">${esc(N(d.main))}</td><td class="num">${esc(N(d.acts))}</td>${decs.map((x) => `<td class="num">${esc(N(+(d.by_decade || {})[x] || 0))}</td>`).join("")}</tr>`).join("")}</tbody>
    </table></div></details>`;
  main.innerHTML = pageHead(`${crumbs([[t.crumbHome, "#/"], [t.nav.texts, "#/texts"], [V.catCrumb, ""]])}
      <h1>${esc(V.catH1)}</h1><p class="lede">${esc(F(V.catLede(N(cats.domains.length), cats.domains.length)))}</p>`,
    `<h2 class="ph-h" id="how">${esc(V.countH)}</h2>
      <p class="small">${esc(F(V.countRule(N(cats.total_acts), cats.total_acts, N(cats.acts_with_domain))))}</p>
      <details class="cd-more"${WIDE.matches ? " open" : ""}><summary>${esc(V.countMore)}</summary>
      <p class="small">${esc(F(V.multiRule(N(cats.acts_in_several_domains), N(sumMain))))}</p>
      <h3 class="cd-h3">${esc(V.srcH)}</h3>
      <ul class="ledger cd-src">${["card", "title", "sector"].filter((k) => src[k] != null).map((k) => `<li><span>${esc(F(V.src[k]))}</span><b>${esc(N(src[k]))}</b></li>`).join("")}</ul>
      <p class="small muted">${esc(F(V.srcNote))}</p></details>`, "cd-head") +
    `<section class="band" aria-labelledby="cd-gh"><div class="wrap">
      <div class="cd-gridhead"><h2 id="cd-gh">${esc(V.gridH)}</h2><p class="intro">${esc(F(V.gridIntro(d0, d1)))}</p></div>
      <ul class="cd-grid" id="cd-grid">${cats.domains.map(tile).join("")}</ul>
      ${table}
    </div></section>
    <section class="band tint" aria-labelledby="cd-kh"><div class="wrap cd-kinds-wrap">
      <div><h2 id="cd-kh">${esc(V.kindsH)}</h2><p class="intro">${esc(F(V.kindsIntro(N(withK), N(Math.max(0, cats.total_acts - withK)))))}</p><p class="small muted">${esc(F(V.kindsNote))}</p></div>
      <ul class="ledger cd-kinds">${cats.kinds.map((k) => `<li data-kind="${esc(k.id)}"><a href="#/kinds/${encodeURIComponent(k.id)}">${esc(L(k.label))}</a><b>${esc(N(k.acts))}</b></li>`).join("")}</ul>
    </div></section>` +
    nextLinks([[V.toTexts, "#/texts"], [V.toDir, "#/institutions"]], V.moreH);
}

function readP(q, cats) {
  const def = S.lang === "ar" ? "ar" : "fr";
  const e = q.get("edition");
  const yr = (k) => (/^\d{4}$/.test(q.get(k) || "") ? q.get(k) : "");
  const P = {
    status: STATUSES.includes(q.get("status")) ? q.get("status") : "",
    type: TYPE_ORDER.includes(q.get("type")) ? q.get("type") : "",
    kind: cats.kinds.some((k) => k.id === q.get("kind")) ? q.get("kind") : "",
    ed: e === "ar" || e === "fr" ? e : e === "both" || e === "all" ? "both" : def,
    edSet: ["ar", "fr", "both", "all"].includes(e),
    from: yr("from"), to: yr("to"),
    main: q.get("main") === "0" ? 0 : 1,
  };
  let swapped = false;
  if (P.from && P.to && +P.from > +P.to) { [P.from, P.to] = [P.to, P.from]; swapped = true; }
  return [P, swapped];
}
const STATUSES = ["presumed_in_force", "amended", "partly_repealed_contrary_provisions", "repealed"];
const defaults = () => ({ status: "", type: "", kind: "", ed: S.lang === "ar" ? "ar" : "fr", edSet: false, from: "", to: "", main: 1 });
export function apiURL(id, P, limit = 1, offset = 0) {
  const n = new URLSearchParams({ main: P.main ? "1" : "0" });
  if (P.type) n.set("type", P.type);
  if (P.kind) n.set("kind", P.kind);
  if (P.status) n.set("status", P.status);
  if (P.ed !== "both") n.set("edition", P.ed);
  if (P.from) n.set("from", P.from);
  if (P.to) n.set("to", P.to);
  n.set("limit", String(limit));
  if (offset) n.set("offset", String(offset));
  return `/api/categories/${encodeURIComponent(id)}/acts?${n}`;
}
export function hashOf(id, P, full = false) {
  const n = new URLSearchParams();
  if (P.type) n.set("type", P.type);
  if (P.kind) n.set("kind", P.kind);
  if (P.status) n.set("status", P.status);
  if (P.edSet || full) n.set("edition", P.ed);
  if (P.from) n.set("from", P.from);
  if (P.to) n.set("to", P.to);
  n.set("main", P.main ? "1" : "0");
  return `#/categories/${encodeURIComponent(id)}?${n}`;
}

export async function renderCategory(main, id, q) {
  main.innerHTML = placeholder(6);
  let cats;
  try { [cats] = await Promise.all([getCats(), cssOnce()]); } catch (err) { return errorBox(main, () => renderCategory(main, id, q), err); }
  const dom = cats.domains.find((d) => d.id === id);
  if (!dom) return errorBox(main, () => renderCategory(main, id, q), { status: 404 });
  const st = await getStats().catch(() => null);
  const t = S.T, V = t.v4, label = L(dom.label);
  let [P, swapped] = readP(q, cats);
  const sec = Math.max(0, dom.acts - dom.main);
  const chip = (k, v, text) => `<button type="button" class="cd-chip" data-k="${k}" data-v="${esc(v)}" aria-pressed="false"><span>${esc(text)}</span><b data-c></b></button>`;
  main.innerHTML = pageHead(`${crumbs([[t.crumbHome, "#/"], [t.nav.texts, "#/texts"], [V.catCrumb, "#/categories"], [label, ""]])}
      <h1>${esc(label)}</h1>
      <p class="lede">${esc(F(V.mainSent(N(dom.main), dom.main) + t.comma + V.secLine(N(sec), sec) + "."))}</p>
      ${dom.reference ? `<p class="cd-refline small muted">${esc(F(V.refLbl + colon()))}<bdi dir="ltr">${esc(dom.reference)}</bdi></p>` : ""}`,
    `<h2 class="ph-h">${esc(V.aboutListH)}</h2><ul class="cd-notes">${V.aboutList.map((x) => `<li>${esc(F(x))}</li>`).join("")}</ul>
      <p class="cd-acts"><button type="button" class="btn quiet small" id="cd-copy">${esc(V.copyList)}</button><a class="go" href="#/categories#how">${esc(V.howCount)}</a></p>`, "cd-head") +
    `<section class="band cd-band"><div class="wrap cd-layout">
      <div class="cd-filters" id="cd-filters" role="group" aria-labelledby="cd-fh">
        <h2 id="cd-fh">${esc(V.filtersH)}</h2>
        <fieldset class="cd-fs"><legend>${esc(V.fType)}</legend><div class="cd-chips" id="cd-type">${chip("type", "", V.all)}${TYPE_ORDER.map((k) => chip("type", k, t.texts.typesPl[k] || k)).join("")}</div></fieldset>
        <fieldset class="cd-fs"><legend>${esc(V.fKind)}</legend><div class="cd-chips" id="cd-kind">${chip("kind", "", V.all)}${cats.kinds.map((k) => chip("kind", k.id, L(k.label))).join("")}</div><p class="cd-note">${esc(F(V.kindNote))}</p></fieldset>
        <fieldset class="cd-fs"><legend>${esc(V.fStatus)}</legend><div class="cd-chips" id="cd-status">${chip("status", "", V.all)}${STATUSES.map((k) => chip("status", k, t.status[k] || k)).join("")}</div></fieldset>
        <fieldset class="cd-fs"><legend>${esc(V.fEd)}</legend><div class="cd-chips" id="cd-ed">${["ar", "fr", "both"].map((k) => chip("ed", k, V.ed[k])).join("")}</div></fieldset>
        <form class="cd-fs cd-years" id="cd-years" novalidate><fieldset><legend>${esc(V.fYears)}</legend>
          <div class="cd-yrow"><span class="field"><label for="cd-from">${esc(V.yFrom)}</label><input id="cd-from" inputmode="numeric" maxlength="4" autocomplete="off" dir="ltr" aria-describedby="cd-yerr"></span>
          <span class="field"><label for="cd-to">${esc(V.yTo)}</label><input id="cd-to" inputmode="numeric" maxlength="4" autocomplete="off" dir="ltr" aria-describedby="cd-yerr"></span>
          <button type="submit" class="btn small">${esc(V.apply)}</button></div>
          <p class="cd-err" id="cd-yerr" role="alert" hidden></p>
          <button type="button" class="cd-link" id="cd-allyears" hidden>${esc(V.allYears)}</button></fieldset></form>
        <p class="cd-check"><input type="checkbox" id="cd-sec"><label for="cd-sec">${esc(V.secondary)}</label></p>
        <p class="cd-resetp"><button type="button" class="cd-link" id="cd-reset">${esc(V.reset)}</button></p>
      </div>
      <div class="cd-res">
        <h2 class="sr">${esc(V.listH)}</h2>
        <p class="res-count" id="cd-count" role="status" aria-live="polite"></p>
        <p class="note-swap" id="cd-swap" role="status" hidden>${esc(F(V.swapped))}</p>
        <ul class="results" id="cd-list"></ul>
        <p><button type="button" class="btn quiet" id="cd-more" hidden></button></p>
      </div>
    </div></section>
    <section class="band cd-chart-band" aria-labelledby="cd-ch"><div class="wrap">
      <h2 id="cd-ch">${esc(V.chartH)}</h2><p class="viz-def">${esc(F(V.chartDef))}</p>
      <div id="cd-chart" class="cd-chart" aria-busy="true"></div>
    </div></section>` +
    nextLinks([[V.toCats, "#/categories"], [V.toTexts, "#/texts"], [V.toDir, "#/institutions"]], V.moreH);

  const root = $(".cd-layout", main), list = $("#cd-list"), more = $("#cd-more"), count = $("#cd-count");
  const decs = Object.keys(dom.by_decade || {}).map(Number).sort((a, b) => a - b);
  let gen = 0, offset = 0, total = 0;

  const sync = () => {
    for (const b of root.querySelectorAll(".cd-chip")) {
      const k = b.dataset.k, v = b.dataset.v;
      b.setAttribute("aria-pressed", String((k === "ed" ? P.ed : P[k]) === v));
    }
    $("#cd-from").value = P.from; $("#cd-to").value = P.to;
    $("#cd-allyears").hidden = !(P.from || P.to);
    $("#cd-sec").checked = !P.main;
  };
  const loadPage = async (g) => {
    let r;
    try { r = await fetchList(apiURL(id, P, PAGE, offset)); } catch (err) {
      if (g !== gen || !list.isConnected) return;
      count.textContent = "";
      list.insertAdjacentHTML("beforeend", `<li><p role="alert">${esc(F(errorText(err)))}</p></li>`); more.hidden = true; return;
    }
    if (g !== gen || !list.isConnected) return;
    total = r.total;
    count.textContent = F(total ? V.acts(N(total), total) + V.newest : V.empty);
    if (!total && !offset) list.innerHTML = emptyHTML();
    else list.insertAdjacentHTML("beforeend", r.rows.map(actRow).join(""));
    offset += r.rows.length;
    const left = Math.min(PAGE, total - offset);
    more.hidden = left <= 0 || !r.rows.length;
    if (!more.hidden) more.textContent = V.more(N(left), left);
    const rb = list.querySelector("[data-reset]"); if (rb) rb.onclick = () => { P = defaults(); apply(); };
  };
  const emptyHTML = () => {
    const sug = [];
    if (P.from || P.to) sug.push(V.sug.years);
    if (P.ed !== "both") sug.push(V.sug.ed);
    if (P.main) sug.push(V.sug.main);
    if (P.type) sug.push(V.sug.type);
    if (P.kind) sug.push(V.sug.kind);
    if (P.status) sug.push(V.sug.status);
    return `<li class="cd-empty">${sug.length ? `<p>${esc(F(V.tryP(sug)))}</p>` : ""}<p><button type="button" class="btn quiet small" data-reset>${esc(V.reset)}</button></p></li>`;
  };
  const counts = (g) => {
    const live = () => g === gen && root.isConnected;
    for (const b of root.querySelectorAll(".cd-chip")) {
      const k = b.dataset.k, v = b.dataset.v, c = b.querySelector("[data-c]");
      const Q = { ...P, [k]: v };
      c.textContent = ""; b.classList.add("wait");
      countOf(apiURL(id, Q), live).then((n) => {
        if (!live()) return;
        c.textContent = N(n); b.classList.remove("wait");
        b.disabled = n === 0 && b.getAttribute("aria-pressed") !== "true";
      }).catch(() => {});
    }
  };
  const chart = async (g) => {
    const live = () => g === gen && root.isConnected;
    const box = $("#cd-chart"); box.setAttribute("aria-busy", "true");
    const Q = { ...P, from: "", to: "" };
    let vals, all;
    try {
      [all, ...vals] = await Promise.all([countOf(apiURL(id, Q), live), ...decs.map((d) => countOf(apiURL(id, { ...Q, from: String(d), to: String(d + 9) }), live))]);
    } catch (err) { if (live() && !err.stale) { box.removeAttribute("aria-busy"); box.innerHTML = `<p role="alert">${esc(F(errorText(err)))}</p>`; } return; }
    if (!live()) return;
    const mx = Math.max(1, ...vals), undated = Math.max(0, all - vals.reduce((s, v) => s + v, 0));
    const last = decs[decs.length - 1], y1 = st && +st.totals.last_year;
    const notes = [undated ? V.undated(N(undated), undated) : "", y1 && last != null && y1 < last + 9 ? V.notOver(last) : ""].filter(Boolean);
    box.removeAttribute("aria-busy");
    box.innerHTML = `<div class="cd-cols" dir="ltr" aria-hidden="true">${decs.map((d, i) => `<div class="cd-col"><span class="cd-v">${esc(N(vals[i]))}</span><span class="cd-bar"><i style="block-size:${((vals[i] / mx) * 100).toFixed(1)}%"></i></span><span class="cd-d">${esc(V.decade(d))}</span></div>`).join("")}</div>
      ${notes.length ? `<p class="viz-note">${esc(F(notes.join(" ")))}</p>` : ""}
      <details class="viz-table cd-twin"><summary>${esc(V.tableSum)}</summary><table><caption>${esc(F(V.chartCap(label)))}</caption>
        <thead><tr><th scope="col">${esc(V.colDecade)}</th><th scope="col" class="num">${esc(V.colActs)}</th></tr></thead>
        <tbody>${decs.map((d, i) => `<tr><th scope="row">${esc(V.decade(d))}</th><td class="num">${esc(N(vals[i]))}</td></tr>`).join("")}</tbody></table></details>`;
  };
  const apply = (first = false) => {
    const g = ++gen;
    history.replaceState(history.state, "", hashOf(id, P));
    sync();
    if (!first) $("#cd-swap").hidden = true;
    offset = 0; total = 0; list.innerHTML = ""; more.hidden = true; count.textContent = V.counting;
    counts(g); chart(g);
    return loadPage(g);
  };

  root.addEventListener("click", (e) => {
    const b = e.target.closest(".cd-chip");
    if (!b || b.disabled) return;
    const k = b.dataset.k, v = b.dataset.v;
    if ((k === "ed" ? P.ed : P[k]) === v) return;
    P = { ...P, [k]: v, ...(k === "ed" ? { edSet: true } : {}) };
    apply();
  });
  $("#cd-sec").onchange = (e) => { P = { ...P, main: e.target.checked ? 0 : 1 }; apply(); };
  $("#cd-years").onsubmit = (e) => {
    e.preventDefault();
    const f = $("#cd-from").value.trim(), to = $("#cd-to").value.trim(), err = $("#cd-yerr");
    const bad = [f, to].some((x) => x && !/^\d{4}$/.test(x));
    err.hidden = !bad; err.textContent = bad ? V.yErr : "";
    if (bad) return;
    let a = f, z = to, sw = false;
    if (a && z && +a > +z) { [a, z] = [z, a]; sw = true; }
    P = { ...P, from: a, to: z };
    apply().then(() => { $("#cd-swap").hidden = !sw; });
  };
  $("#cd-allyears").onclick = () => { P = { ...P, from: "", to: "" }; apply(); $("#cd-from").focus(); };
  $("#cd-reset").onclick = () => { P = defaults(); apply(); };
  $("#cd-copy").onclick = (e) => copyText(location.href.split("#")[0] + hashOf(id, P, true), e.currentTarget);
  more.onclick = () => { const n0 = list.children.length; more.hidden = true; loadPage(gen).then(() => { const a = list.children[n0] && list.children[n0].querySelector("a"); if (a) a.focus(); }); };
  $("#cd-swap").hidden = !swapped;
  await apply(true);
}
