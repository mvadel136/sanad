import "./i18n4.js";
import { esc } from "./fmt.js";
import { S, $, F, N, I, api, crumbs, pageHead, errorBox, placeholder, errorText, nextLinks } from "./core.js";
import { cssOnce, fetchList, actRow, PAGE } from "./categories.js";

export const DIR_HREF = "#/institutions";
const instHref = (id) => `#/institution/${encodeURIComponent(id)}`;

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
const OTHER_SECTOR = "Autre / non classé";
const sectorLabel = (s, lang = S.lang) => (lang === "fr" ? s : (SECTORS[s] || [s, s])[lang === "ar" ? 0 : 1]);

export const fold = (s) => String(s || "").normalize("NFKD").replace(/\p{M}/gu, "").replace(/ـ/g, "").replace(/[أإآٱ]/g, "ا").replace(/ى/g, "ي").replace(/ة/g, "ه")
  .toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
const hits = (tokens, hay) => tokens.every((w) => hay.includes(w));

let INST = null;
function getInst() {
  if (!INST) INST = api("/api/institutions").catch((e) => { INST = null; throw e; });
  return INST;
}

const yrs = (a, b) => (a && b && a !== b ? `${a}–${b}` : a || b || "");
const NAMES_SHOWN = 5;
function splitNames(names) {
  const real = names.filter((n) => !n.alias);
  const top = [...real].sort((a, b) => (b.n || 0) - (a.n || 0)).slice(0, NAMES_SHOWN);
  const rest = real.filter((n) => !top.includes(n)).sort((a, b) => (b.n || 0) - (a.n || 0));
  top.sort((a, b) => (+a.first || 9999) - (+b.first || 9999) || (b.n || 0) - (a.n || 0));
  return [top, rest];
}
function lnItem(n, y0, y1, tokens) {
  const span = Math.max(1, y1 - y0 + 1), f = +n.first, l = +n.last || f;
  const bar = f ? `<i style="margin-inline-start:${(((Math.max(f, y0) - y0) / span) * 100).toFixed(2)}%;inline-size:${Math.max(0.8, ((Math.min(l, y1) - Math.max(f, y0) + 1) / span) * 100).toFixed(2)}%"></i>` : "";
  const hit = tokens && tokens.length && hits(tokens, fold(n.name));
  return `<li class="ln-li${hit ? " hit" : ""}"><span class="ln-track" dir="ltr" aria-hidden="true">${bar}</span><span class="ln-t"><span class="ln-name" lang="fr" dir="ltr">${esc(n.name)}</span>${n.first ? `<bdi class="ln-y" dir="ltr">${esc(yrs(n.first, n.last))}</bdi>` : ""}</span></li>`;
}
function lineage(names, y0, y1, tokens, V) {
  const [top, rest] = splitNames(names);
  const restHit = tokens && tokens.length && rest.some((n) => hits(tokens, fold(n.name)));
  return `<ul class="ln">${top.map((n) => lnItem(n, y0, y1, tokens)).join("")}</ul>${rest.length ? `<details class="ln-more"${restHit ? " open" : ""}><summary>${esc(V.otherNames(N(rest.length), rest.length))}</summary><ul class="ln">${rest.map((n) => lnItem(n, y0, y1, tokens)).join("")}</ul></details>` : ""}`;
}
const axisRow = (y0, y1) => `<div class="ln-axisrow" aria-hidden="true"><span class="ln-axis" dir="ltr"><span>${esc(String(y0))}</span><span>${esc(String(y1))}</span></span></div>`;
const yearSpan = (names) => {
  const ys = names.filter((n) => !n.alias).flatMap((n) => [+n.first, +n.last]).filter(Boolean);
  return ys.length ? [Math.min(...ys), Math.max(...ys)] : [0, 0];
};

export async function renderDirectory(main, q) {
  main.innerHTML = placeholder(6);
  let d;
  try { [d] = await Promise.all([getInst(), cssOnce()]); } catch (err) { return errorBox(main, () => renderDirectory(main, q), err); }
  const t = S.T, V = t.v4;
  let query = (q.get("q") || "").trim(), scope = ["national", "international"].includes(q.get("scope")) ? q.get("scope") : "all", full = false;
  const mins = [...d.ministries].sort((a, b) => (a.sector === OTHER_SECTOR) - (b.sector === OTHER_SECTOR) || b.acts - a.acts);
  const [y0, y1] = yearSpan(mins.flatMap((m) => m.names));
  const minHay = new Map(mins.map((m) => [m.id, fold([m.sector, sectorLabel(m.sector, "ar"), sectorLabel(m.sector, "en"), ...m.names.map((n) => n.name)].join(" | "))]));
  const bodHay = new Map(d.bodies.map((b) => [b.id, fold([b.id, b.name, ...(b.names || []).map((n) => n.name)].join(" | "))]));
  const ex = (d.bodies.find((b) => b.scope === "national") || d.bodies[0] || {}).id || "";
  main.innerHTML = pageHead(`${crumbs([[t.crumbHome, "#/"], [V.dirH1, ""]])}
      <h1>${esc(V.dirH1)}</h1><p class="lede">${esc(F(V.dirLede))}</p>
      <form class="ask dir-find" role="search" id="dir-f"><label class="sr" for="dir-q">${esc(V.find)}</label>
        <input id="dir-q" type="search" dir="auto" autocomplete="off" enterkeyhint="search" placeholder="${esc(V.findPh)}" value="${esc(query)}" aria-describedby="dir-hint"><button class="btn" type="submit">${esc(t.search)}</button></form>
      <p class="hint" id="dir-hint">${esc(F(V.findHint))}</p><p class="hint dir-status" id="dir-status" role="status" aria-live="polite"></p>`,
    `<h2 class="ph-h">${esc(V.dirSrcH)}</h2>${V.dirSrc(ex).map((x) => `<p class="small">${esc(F(x))}</p>`).join("")}`, "dir-head") +
    `<section class="band" aria-labelledby="dir-mh"><div class="wrap">
      <div class="dir-sechead"><h2 id="dir-mh">${esc(V.minH)}</h2><p class="intro">${esc(F(V.minIntro(y0, y1)))}</p></div>
      <div class="dir-mins-wrap">${axisRow(y0, y1)}<ul class="dir-mins" id="dir-mins"></ul></div>
    </div></section>
    <section class="band tint" aria-labelledby="dir-bh"><div class="wrap">
      <div class="dir-sechead"><h2 id="dir-bh">${esc(V.bodH)}</h2></div>
      <fieldset class="cd-fs dir-scope"><legend>${esc(V.scope)}</legend><div class="cd-chips" id="dir-scope">${["all", "national", "international"].map((k) => `<button type="button" class="cd-chip" data-v="${k}" aria-pressed="${scope === k}"><span>${esc(V.scopes[k])}</span><b data-c></b></button>`).join("")}</div></fieldset>
      <p class="res-count" id="dir-bcount"></p>
      <ul class="dir-bodies" id="dir-bodies"></ul>
      <p><button type="button" class="btn quiet" id="dir-all" hidden></button></p>
    </div></section>` +
    nextLinks([[V.toCats, "#/categories"], [V.toTexts, "#/texts"]], V.moreH);

  const minRow = (m, tokens) => `<li class="dir-min" data-id="${esc(m.id)}">
      <div class="dir-min-h"><h3><a href="${instHref(m.id)}">${esc(sectorLabel(m.sector))}</a></h3><p class="dir-n">${esc(V.acts(N(m.acts), m.acts))}</p></div>
      <div class="dir-min-names">${lineage(m.names, y0, y1, tokens, V)}</div></li>`;
  const bodyRow = (b) => {
    const al = (b.names || []).filter((n) => n.alias).map((n) => n.name);
    return `<li class="dir-body" data-id="${esc(b.id)}" data-scope="${esc(b.scope)}"><a href="${instHref(b.id)}"><b class="dir-acr" lang="fr" dir="ltr">${esc(b.id)}</b><span class="dir-full" lang="fr" dir="ltr">${esc(b.name)}</span></a>
      ${al.length ? `<span class="dir-al">${esc(F(V.alias(""))).trim()} <bdi lang="fr" dir="ltr">${esc(al.join(", "))}</bdi></span>` : ""}
      <span class="dir-y">${b.first ? `<bdi dir="ltr">${esc(yrs(b.first, b.last))}</bdi>` : ""}</span><span class="dir-n">${esc(V.acts(N(b.acts), b.acts))}</span></li>`;
  };
  const draw = () => {
    const tokens = fold(query).split(" ").filter(Boolean);
    const ms = tokens.length ? mins.filter((m) => hits(tokens, minHay.get(m.id))) : mins;
    const bs = tokens.length ? d.bodies.filter((b) => hits(tokens, bodHay.get(b.id))) : d.bodies;
    const shown = scope === "all" ? bs : bs.filter((b) => b.scope === scope);
    $("#dir-mins").innerHTML = ms.length ? ms.map((m) => minRow(m, tokens)).join("") : `<li class="dir-none">${esc(F(V.noMatch))}</li>`;
    for (const b of $$q("#dir-scope .cd-chip")) {
      const n = b.dataset.v === "all" ? bs.length : bs.filter((x) => x.scope === b.dataset.v).length;
      b.querySelector("[data-c]").textContent = N(n);
      b.setAttribute("aria-pressed", String(scope === b.dataset.v));
      b.disabled = n === 0 && scope !== b.dataset.v;
    }
    const cut = !tokens.length && !full && shown.length > PAGE ? shown.slice(0, PAGE) : shown;
    $("#dir-bodies").innerHTML = cut.length ? cut.map(bodyRow).join("") : `<li class="dir-none">${esc(F(V.noMatch))}</li>`;
    $("#dir-bcount").textContent = F(V.bodies(N(shown.length), shown.length));
    const all = $("#dir-all");
    all.hidden = cut.length >= shown.length;
    if (!all.hidden) all.textContent = V.showAll(N(shown.length));
    $("#dir-status").textContent = tokens.length ? F(!ms.length && !shown.length ? V.noMatch : V.matches(N(ms.length), ms.length, N(shown.length), shown.length)) : "";
    const n = new URLSearchParams(); if (query) n.set("q", query); if (scope !== "all") n.set("scope", scope);
    history.replaceState(history.state, "", DIR_HREF + (n.toString() ? "?" + n : ""));
  };
  const $$q = (s) => [...main.querySelectorAll(s)];
  let timer = 0;
  $("#dir-q").addEventListener("input", (e) => { clearTimeout(timer); timer = setTimeout(() => { query = e.target.value.trim(); draw(); }, 220); });
  $("#dir-f").onsubmit = (e) => { e.preventDefault(); clearTimeout(timer); query = $("#dir-q").value.trim(); draw(); };
  $("#dir-scope").onclick = (e) => { const b = e.target.closest(".cd-chip"); if (!b || b.disabled || b.dataset.v === scope) return; scope = b.dataset.v; full = false; draw(); };
  $("#dir-all").onclick = () => { const n0 = $("#dir-bodies").children.length; full = true; draw(); const a = $("#dir-bodies").children[n0]; if (a) a.querySelector("a").focus(); };
  draw();
}

const ROLE_ORDER = ["creation", "organisation", "appointment", "finance", "agreement", "dissolution"];
const ROLE_SHOWN = 10;

export async function renderInstitution(main, id, q) {
  main.innerHTML = placeholder(6);
  let first;
  try { [first] = await Promise.all([fetchList(`/api/institution/${encodeURIComponent(id)}?limit=${PAGE}`), cssOnce()]); }
  catch (err) { return errorBox(main, () => renderInstitution(main, id, q), err); }
  const t = S.T, V = t.v4, x = first.rows, total = first.total;
  const isMin = x.kind === "ministry" || String(x.id || id).startsWith("min:");
  const title = isMin ? sectorLabel(x.sector) : `${x.name} (${x.id})`;
  const names = x.names || [];
  const [y0, y1] = yearSpan(names);
  const aliases = names.filter((n) => n.alias).map((n) => n.name);
  const roleCounts = x.roles && typeof x.roles === "object" ? Object.entries(x.roles).filter(([, n]) => +n > 0) : [];
  const grouped = roleCounts.length > 0 && (x.texts || []).some((a) => a.role);
  const roleIds = grouped ? [...ROLE_ORDER.filter((r) => x.roles[r] > 0), ...roleCounts.map(([r]) => r).filter((r) => !ROLE_ORDER.includes(r) && r !== "other"), ...(x.roles.other > 0 ? ["other"] : [])] : [];
  const roleName = (r) => V.roles[r] || r;
  let role = roleIds.includes(q.get("role")) ? q.get("role") : "all";
  main.innerHTML = pageHead(`${crumbs([[t.crumbHome, "#/"], [V.dirH1, DIR_HREF], [title, ""]])}
      <h1${isMin ? "" : ' lang="fr" dir="ltr"'}>${esc(title)}</h1>
      <p class="lede">${esc(F(V.instActs(N(x.acts ?? total), x.acts ?? total)))}</p>`,
    `<h2 class="ph-h">${esc(V.namesH)}</h2>
      ${names.some((n) => !n.alias) ? `<div class="in-names">${y0 ? axisRow(y0, y1) : ""}${lineage(names, y0, y1, null, V)}</div>` : ""}
      ${aliases.length ? `<p class="small">${esc(F(V.alias(""))).trim()} <bdi lang="fr" dir="ltr">${esc(aliases.join(", "))}</bdi></p>` : ""}`, "in-head") +
    `<section class="band" aria-labelledby="in-th"><div class="wrap in-texts">
      <h2 id="in-th">${esc(V.textsH)}</h2>
      <p class="notice"><span>${esc(F(isMin ? V.howMin : V.howBody(x.id || id)))}</span></p>
      ${grouped ? `<fieldset class="cd-fs in-roles"><legend>${esc(V.fRole)}</legend><div class="cd-chips" id="in-roles">
        <button type="button" class="cd-chip" data-v="all" aria-pressed="${role === "all"}"><span>${esc(V.all)}</span><b>${esc(N(total))}</b></button>
        ${roleIds.map((r) => `<button type="button" class="cd-chip" data-v="${esc(r)}" aria-pressed="${role === r}"><span>${esc(roleName(r))}</span><b>${esc(N(x.roles[r]))}</b></button>`).join("")}
        </div><p class="cd-note">${esc(F(V.roleNote))}</p></fieldset>` : ""}
      <p class="res-count" id="in-count" role="status" aria-live="polite"></p>
      <div id="in-body"></div>
      <p><button type="button" class="btn quiet" id="in-more" hidden></button></p>
    </div></section>` +
    nextLinks([[V.toDir, DIR_HREF], [V.toCats, "#/categories"], [V.toTexts, "#/texts"]], V.moreH);

  const body = $("#in-body"), more = $("#in-more"), count = $("#in-count");
  const url = (off, lim) => `/api/institution/${encodeURIComponent(id)}?offset=${off}&limit=${lim}`;
  if (!grouped) {
    body.innerHTML = `<ul class="results" id="in-list"></ul>`;
    const list = $("#in-list");
    let offset = 0;
    const add = (rows) => {
      list.insertAdjacentHTML("beforeend", rows.map(actRow).join(""));
      offset += rows.length;
      const left = Math.min(PAGE, total - offset);
      more.hidden = left <= 0 || !rows.length;
      if (!more.hidden) more.textContent = V.more(N(left), left);
    };
    count.textContent = F(V.acts(N(total), total) + (total ? V.newest : ""));
    add(x.texts || []);
    more.onclick = async () => {
      const n0 = list.children.length; more.hidden = true;
      let r;
      try { r = await fetchList(url(offset, PAGE)); } catch (err) { list.insertAdjacentHTML("beforeend", `<li><p role="alert">${esc(F(errorText(err)))}</p></li>`); return; }
      if (!list.isConnected) return;
      add(r.rows.texts || []);
      const a = list.children[n0] && list.children[n0].querySelector("a"); if (a) a.focus();
    };
    return;
  }
  count.textContent = t.v4.counting;
  let all = [...(x.texts || [])];
  try {
    while (all.length < total) {
      const r = await fetchList(url(all.length, 100));
      const rows = r.rows.texts || [];
      if (!rows.length) break;
      all = all.concat(rows);
    }
  } catch (err) { if (body.isConnected) body.innerHTML = `<p role="alert">${esc(F(errorText(err)))}</p>`; }
  if (!body.isConnected) return;
  const by = new Map(roleIds.map((r) => [r, []]));
  for (const a of all) { const r = by.has(a.role) ? a.role : "other"; if (!by.has(r)) by.set(r, []); by.get(r).push(a); }
  const draw = () => {
    for (const b of main.querySelectorAll("#in-roles .cd-chip")) b.setAttribute("aria-pressed", String(b.dataset.v === role));
    const n = role === "all" ? total : +x.roles[role] || 0;
    count.textContent = F(V.acts(N(n), n) + (n ? V.newest : ""));
    if (role === "all") {
      body.innerHTML = [...by].filter(([, L]) => L.length).map(([r, L]) => `<section class="in-role" aria-labelledby="in-r-${esc(r)}">
        <h3 id="in-r-${esc(r)}">${esc(roleName(r))} <span class="in-rn">${esc(N(+x.roles[r] || L.length))}</span></h3>
        <ul class="results">${L.slice(0, ROLE_SHOWN).map(actRow).join("")}</ul>
        ${L.length > ROLE_SHOWN ? `<p><button type="button" class="btn quiet small" data-role="${esc(r)}">${esc(V.more(N(L.length - ROLE_SHOWN), L.length - ROLE_SHOWN))}</button></p>` : ""}</section>`).join("");
    } else body.innerHTML = `<ul class="results">${(by.get(role) || []).map(actRow).join("")}</ul>`;
    const n2 = new URLSearchParams(); if (role !== "all") n2.set("role", role);
    history.replaceState(history.state, "", instHref(id) + (n2.toString() ? "?" + n2 : ""));
  };
  body.onclick = (e) => {
    const b = e.target.closest("[data-role]"); if (!b) return;
    const sec = b.closest(".in-role"), ul = sec.querySelector("ul"), L = by.get(b.dataset.role), n0 = ul.children.length;
    ul.insertAdjacentHTML("beforeend", L.slice(n0).map(actRow).join(""));
    b.parentElement.remove();
    const a = ul.children[n0] && ul.children[n0].querySelector("a"); if (a) a.focus();
  };
  $("#in-roles").onclick = (e) => { const b = e.target.closest(".cd-chip"); if (!b || b.dataset.v === role) return; role = b.dataset.v; draw(); };
  draw();
}
