import "./i18n4.js";
import { esc } from "./fmt.js";
import { S, $, F, N, crumbs, pageHead, errorBox, placeholder, api, nextLinks, errorText } from "./core.js";
import { PAGE, cssOnce, fetchList, countOf, actRow } from "./categories.js";

const TYPES = ["loi", "ordonnance", "décret", "arrêté", "décision", "circulaire", "délibération"];
const STATUSES = ["presumed_in_force", "amended", "partly_repealed_contrary_provisions", "repealed"];
const L = (o) => (o && (o[S.lang] || o.fr)) || "";
const year = (v) => (/^\d{4}$/.test(v || "") ? v : "");

function readP(q, cats) {
  const e = q.get("edition");
  return {
    type: TYPES.includes(q.get("type")) ? q.get("type") : "",
    domain: cats.domains.some((d) => d.id === q.get("domain")) ? q.get("domain") : "",
    status: STATUSES.includes(q.get("status")) ? q.get("status") : "",
    ed: e === "ar" || e === "fr" ? e : e === "both" ? "both" : (S.lang === "ar" ? "ar" : "fr"),
    edSet: ["ar", "fr", "both"].includes(e),
    from: year(q.get("from")), to: year(q.get("to")),
  };
}
const apiURL = (id, P, limit = 1, offset = 0) => {
  const n = new URLSearchParams();
  for (const k of ["type", "domain", "status", "from", "to"]) if (P[k]) n.set(k, P[k]);
  if (P.ed !== "both") n.set("edition", P.ed);
  n.set("limit", String(limit));
  if (offset) n.set("offset", String(offset));
  return `/api/kinds/${encodeURIComponent(id)}/acts?${n}`;
};
const hashOf = (id, P) => {
  const n = new URLSearchParams();
  for (const k of ["type", "domain", "status", "from", "to"]) if (P[k]) n.set(k, P[k]);
  if (P.edSet) n.set("edition", P.ed);
  return `#/kinds/${encodeURIComponent(id)}${n.toString() ? "?" + n : ""}`;
};

export async function renderKind(main, id, q) {
  main.innerHTML = placeholder(6);
  let cats;
  try { [cats] = await Promise.all([api("/api/categories"), cssOnce()]); } catch (err) { return errorBox(main, () => renderKind(main, id, q), err); }
  const kind = cats.kinds.find((k) => k.id === id);
  if (!kind) return errorBox(main, () => renderKind(main, id, q), { status: 404 });
  const t = S.T, V = t.v4, K = V.kindPage, label = L(kind.label);
  let P = readP(q, cats);
  const chip = (k, v, text) => `<button type="button" class="cd-chip" data-k="${k}" data-v="${esc(v)}" aria-pressed="false"><span>${esc(text)}</span><b data-c></b></button>`;
  main.innerHTML = pageHead(`${crumbs([[t.crumbHome, "#/"], [t.nav.texts, "#/texts"], [V.catCrumb, "#/categories"], [label, ""]])}
      <h1>${esc(label)}</h1><p class="lede">${esc(F(K.lede(N(kind.acts), kind.acts)))}</p>`,
    `<p>${esc(F(V.kindNote))}</p><p>${esc(F(K.counting))}</p><p><a class="go" href="#/categories">${esc(V.toCats)}</a></p>`, "cd-head") +
    `<section class="band cd-band"><div class="wrap cd-layout">
      <div class="cd-filters" role="group" aria-labelledby="kd-fh">
        <h2 id="kd-fh">${esc(V.filtersH)}</h2>
        <fieldset class="cd-fs"><legend>${esc(V.fType)}</legend><div class="cd-chips">${chip("type", "", V.all)}${TYPES.map((k) => chip("type", k, t.texts.typesPl[k] || k)).join("")}</div></fieldset>
        <fieldset class="cd-fs"><legend>${esc(K.fDomain)}</legend><div class="cd-chips">${chip("domain", "", V.all)}${cats.domains.map((d) => chip("domain", d.id, L(d.label))).join("")}</div></fieldset>
        <fieldset class="cd-fs"><legend>${esc(V.fStatus)}</legend><div class="cd-chips">${chip("status", "", V.all)}${STATUSES.map((k) => chip("status", k, t.status[k] || k)).join("")}</div></fieldset>
        <fieldset class="cd-fs"><legend>${esc(V.fEd)}</legend><div class="cd-chips">${["ar", "fr", "both"].map((k) => chip("ed", k, V.ed[k])).join("")}</div></fieldset>
        <form class="cd-fs cd-years" id="kd-years" novalidate><fieldset><legend>${esc(V.fYears)}</legend>
          <div class="cd-yrow"><span class="field"><label for="kd-from">${esc(V.yFrom)}</label><input id="kd-from" inputmode="numeric" maxlength="4" autocomplete="off" dir="ltr" aria-describedby="kd-yerr"></span>
          <span class="field"><label for="kd-to">${esc(V.yTo)}</label><input id="kd-to" inputmode="numeric" maxlength="4" autocomplete="off" dir="ltr" aria-describedby="kd-yerr"></span>
          <button type="submit" class="btn small">${esc(V.apply)}</button></div>
          <p class="cd-err" id="kd-yerr" role="alert" hidden></p></fieldset></form>
        <p class="cd-resetp"><button type="button" class="cd-link" id="kd-reset">${esc(V.reset)}</button></p>
      </div>
      <div class="cd-res">
        <h2 class="sr">${esc(V.listH)}</h2>
        <p class="res-count" id="kd-count" role="status" aria-live="polite"></p>
        <ul class="results" id="kd-list"></ul>
        <p><button type="button" class="btn quiet" id="kd-more" hidden></button></p>
      </div>
    </div></section>` + nextLinks([[V.toCats, "#/categories"], [V.toTexts, "#/texts"], [V.toDir, "#/institutions"]], V.moreH);

  const root = $(".cd-layout", main), list = $("#kd-list"), more = $("#kd-more"), count = $("#kd-count");
  let gen = 0, offset = 0;
  const sync = () => {
    for (const b of root.querySelectorAll(".cd-chip")) b.setAttribute("aria-pressed", String((b.dataset.k === "ed" ? P.ed : P[b.dataset.k]) === b.dataset.v));
    $("#kd-from").value = P.from; $("#kd-to").value = P.to;
  };
  const loadPage = async (g) => {
    let r;
    try { r = await fetchList(apiURL(id, P, PAGE, offset)); } catch (err) {
      if (g !== gen || !list.isConnected) return;
      count.textContent = ""; list.insertAdjacentHTML("beforeend", `<li><p role="alert">${esc(F(errorText(err)))}</p></li>`); more.hidden = true; return;
    }
    if (g !== gen || !list.isConnected) return;
    count.textContent = F(r.total ? V.acts(N(r.total), r.total) + V.newest : V.empty);
    list.insertAdjacentHTML("beforeend", r.rows.map(actRow).join(""));
    offset += r.rows.length;
    const left = Math.min(PAGE, r.total - offset);
    more.hidden = left <= 0 || !r.rows.length;
    if (!more.hidden) more.textContent = V.more(N(left), left);
  };
  const counts = (g) => {
    const live = () => g === gen && root.isConnected;
    for (const b of root.querySelectorAll(".cd-chip")) {
      const k = b.dataset.k, c = b.querySelector("[data-c]");
      c.textContent = ""; b.classList.add("wait");
      countOf(apiURL(id, { ...P, [k]: b.dataset.v }), live).then((n) => {
        if (!live()) return;
        c.textContent = N(n); b.classList.remove("wait");
        b.disabled = n === 0 && b.getAttribute("aria-pressed") !== "true";
      }).catch(() => {});
    }
  };
  const apply = () => {
    const g = ++gen;
    history.replaceState(history.state, "", hashOf(id, P));
    sync(); offset = 0; list.innerHTML = ""; more.hidden = true; count.textContent = V.counting;
    counts(g);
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
  $("#kd-years").onsubmit = (e) => {
    e.preventDefault();
    const f = $("#kd-from").value.trim(), to = $("#kd-to").value.trim(), err = $("#kd-yerr");
    const bad = [f, to].some((x) => x && !/^\d{4}$/.test(x));
    err.hidden = !bad; err.textContent = bad ? V.yErr : "";
    if (bad) return;
    let a = f, z = to; if (a && z && +a > +z) [a, z] = [z, a];
    P = { ...P, from: a, to: z }; apply();
  };
  $("#kd-reset").onclick = () => { P = readP(new URLSearchParams(), cats); apply(); };
  more.onclick = () => { const n0 = list.children.length; more.hidden = true; loadPage(gen).then(() => { const a = list.children[n0] && list.children[n0].querySelector("a"); if (a) a.focus(); }); };
  await apply();
}
