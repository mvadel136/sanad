import { esc } from "./fmt.js";
import { INSTITUTIONS, GLOSSARY, GLOSSARY_UI } from "./copy.js";
import { S, $, $$, F, N, getStats, crumbs, errorBox, placeholder, mailHTML, mailtoHref, pageHead } from "./core.js";

export async function renderInstitutions(main) {
  main.innerHTML = placeholder(6);
  let st;
  try { st = await getStats(); } catch { return errorBox(main, () => renderInstitutions(main)); }
  const t = S.T, c = st.coverage, f = st.findings;
  const V = { frHeld: N(c.fr.held), frExp: N(c.fr.expected), arHeld: N(c.ar.held), arExp: N(c.ar.expected), arY0: c.ar.per_year[0].year,
    checked: N(f.checked), confirmed: N(f.confirmed), rejected: N(f.rejected), unclear: N(f.unclear) };
  const P = INSTITUTIONS[S.lang](V, mailHTML());
  const subject = { ar: "طلب تثبيت سند", fr: "Installation de Sanad", en: "Installing Sanad" }[S.lang];
  main.innerHTML = `${pageHead(`${crumbs([[t.crumbHome, "#/"], [P.h1, ""]])}
      <h1>${esc(P.h1)}</h1>`, `<p class="lede">${esc(F(P.lede))}</p>
      <p class="row" style="margin-block-start:var(--s4)"><a class="btn" href="${esc(mailtoHref(subject))}">${esc(P.write)}</a><a class="go" href="#/method">${esc(P.method)}</a></p>`)}
    <section class="band"><div class="wrap"><h2>${esc(P.giveH)}</h2>
      <div class="three">${P.give.map(([h, p]) => `<div><h3>${esc(h)}</h3><p>${esc(F(p))}</p></div>`).join("")}</div></div></section>
    <section class="band tint"><div class="wrap"><h2>${esc(P.installH)}</h2>
      <ol class="steps">${P.steps.map((s) => `<li>${esc(F(s))}</li>`).join("")}</ol>
      <div class="two-lists"><div><h3>${esc(P.needH)}</h3><ul>${P.need.map((s) => `<li>${esc(F(s))}</li>`).join("")}</ul></div>
        <div><h3>${esc(P.neverH)}</h3><ul>${P.never.map((s) => `<li>${esc(F(s))}</li>`).join("")}</ul></div></div></div></section>
    <section class="band"><div class="wrap two-col even"><div><h2>${esc(P.qualityH)}</h2><p class="intro">${esc(F(P.limits))}</p><p><a class="go" href="#/method#limits">${esc(P.method)}</a> · <a class="go" href="#/errors">${esc(t.foot.errors)}</a> · <a class="go" href="#/coverage">${esc(t.foot.cover)}</a></p></div>
      <ul class="ledger" style="margin:0">${P.quality.map(([n, l]) => `<li><span>${esc(F(l))}</span><b>${esc(n)}</b></li>`).join("")}</ul></div></section>
    <section class="band band-nila"><div class="wrap"><h2>${esc(P.pdH)}</h2><p class="measure">${esc(F(P.pd))}</p><a href="#/legal">${esc(P.pdGo)}</a></div></section>
    <section class="band"><div class="wrap"><h2>${esc(P.contactH)}</h2><p>${F(P.contact)}</p></div></section>`;
}

export function renderGlossary(main, anchor) {
  const t = S.T, G = GLOSSARY_UI[S.lang], li = { ar: 0, fr: 1, en: 2 }[S.lang];
  const order = [li, ...[0, 1, 2].filter((x) => x !== li)];
  const LANGS = ["ar", "fr", "en"];
  main.innerHTML = `${pageHead(`${crumbs([[t.crumbHome, "#/"], [G.h1, ""]])}<h1>${esc(G.h1)}</h1>`, `<p class="lede">${esc(F(G.lede))}</p>
      <p class="notice" style="max-inline-size:40rem"><span>${esc(F(G.review))}</span></p>`)}
    <div class="wrap" style="padding-block-end:var(--s8)">
      <div class="gl-tools"><div class="field"><label for="gq">${esc(G.find)}</label><input id="gq" type="search" dir="auto"></div>
        <div class="gl-groups" role="group" aria-label="${esc(G.h1)}"><button type="button" data-g="" aria-pressed="true">${esc(G.all)}</button>${Object.entries(G.groups).map(([k, l]) => `<button type="button" data-g="${k}" aria-pressed="false">${esc(l)}</button>`).join("")}</div></div>
      <p class="sr" role="status" id="gn"></p>
      <div id="terms">${GLOSSARY.map(([id, grp, type, names, defs]) => `<article class="term" id="${id}" data-g="${grp}">
        <div class="names"><h2 lang="${LANGS[order[0]]}">${esc(F(names[order[0]]))}</h2>${order.slice(1).map((i) => `<span lang="${LANGS[i]}" dir="${LANGS[i] === "ar" ? "rtl" : "ltr"}">${esc(names[i])}</span>`).join("")}</div>
        <p>${esc(F(defs[li]))}</p>
        <p class="small"><span class="grp">${esc(G.groups[grp])}</span>${type ? ` · <a class="go" href="#/texts?type=${encodeURIComponent(type)}">${esc(G.see)}</a>` : ""}</p></article>`).join("")}</div>
      <p id="gnone" hidden>${esc(G.none)}</p>
      <p class="next-links" style="margin-block-start:var(--s6)"><a class="go" href="#/ask">${esc(t.foot.ask)}</a><a class="go" href="#/texts">${esc(t.foot.find)}</a><a class="go" href="#/method">${esc(t.foot.method)}</a></p>
    </div>`;
  let grp = "";
  const apply = () => {
    const v = $("#gq").value.trim().toLowerCase(); let n = 0;
    for (const el of $$("#terms .term")) { const ok = (!grp || el.dataset.g === grp) && (!v || el.textContent.toLowerCase().includes(v)); el.hidden = !ok; n += ok; }
    $("#gnone").hidden = n > 0; $("#gn").textContent = String(n);
  };
  $("#gq").oninput = apply;
  for (const b of $$(".gl-groups button")) b.onclick = () => { grp = b.dataset.g; for (const x of $$(".gl-groups button")) x.setAttribute("aria-pressed", String(x === b)); apply(); };
  if (anchor) { const el = document.getElementById(anchor); if (el) el.classList.add("hit"); }
}
