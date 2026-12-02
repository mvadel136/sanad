import { esc, textLang, frFix } from "./fmt.js";
import { S, $, F, N, I, D, api, crumbs, errorBox, placeholder, errorText, pageHead } from "./core.js";

const law = (x) => { const l = textLang(x || ""); return `lang="${l}" dir="${l === "ar" ? "rtl" : "ltr"}"`; };
const fx = (x) => (textLang(x || "") === "fr" ? frFix(x || "") : x || "");
let facets = null;

export async function renderSources(main, q) {
  const t = S.T, X = t.src;
  const P = { source: q.get("source") || "", kind: q.get("kind") || "", q: (q.get("q") || "").trim() };
  main.innerHTML = placeholder(6);
  try { facets = facets || (await api("/api/sources/facets")); } catch (err) { return errorBox(main, () => renderSources(main, q), err); }
  const bySrc = {};
  for (const r of facets.by) (bySrc[r.source] = bySrc[r.source] || []).push(r);
  const link = (o) => { const n = new URLSearchParams(); for (const [k, v] of Object.entries({ ...P, ...o })) if (v) n.set(k, v); return `#/sources${n.toString() ? "?" + n : ""}`; };
  const cur = (o) => (Object.entries(o).every(([k, v]) => (P[k] || "") === (v || "")) ? ' aria-current="true"' : "");
  main.innerHTML = `${pageHead(`${crumbs([[t.crumbHome, "#/"], [t.nav.texts, "#/texts"], [X.h1, ""]])}
      <h1>${esc(X.h1)}</h1>
      <form class="ask" role="search" id="sf" style="margin-block-start:var(--s5)"><label class="sr" for="sq">${esc(X.find)}</label><input id="sq" type="search" dir="auto" placeholder="${esc(X.findPh)}" value="${esc(P.q)}"><button class="btn" type="submit">${esc(t.search)}</button></form>`,
      `<p class="lede">${esc(F(X.lede(N(facets.carded), N(facets.collected))))}</p><p class="ai-label">${esc(F(X.aiNote))}</p>`)}
    <div class="wrap src-layout">
      <nav class="src-facets" aria-label="${esc(X.docs)}">
        <ul class="ledger"><li><a href="${link({ source: "", kind: "" })}"${cur({ source: "", kind: "" })}>${esc(X.all)}</a><b>${esc(N(facets.carded))}</b></li></ul>
        ${Object.entries(bySrc).map(([src, L]) => `<h2>${esc(X.sources[src] || src)}</h2><ul class="ledger">${L.map((r) => `<li><a href="${link({ source: src, kind: r.kind })}"${cur({ source: src, kind: r.kind })}>${esc(X.kinds[r.kind] || X.kinds.other)}</a><b>${esc(N(r.n))}</b></li>`).join("")}</ul>`).join("")}
      </nav>
      <div><p class="res-count" id="scount" role="status"></p><ul class="src-list" id="slist"></ul><p><button type="button" class="btn quiet" id="smore" hidden>${esc(X.more)}</button></p></div>
    </div>`;
  $("#sf").onsubmit = (e) => { e.preventDefault(); const v = $("#sq").value.trim(); location.hash = link({ q: v }).slice(1); };
  let offset = 0;
  const load = async () => {
    const qs = new URLSearchParams({ ...Object.fromEntries(Object.entries(P).filter(([, v]) => v)), offset: String(offset), limit: "20" });
    let r, total;
    try {
      const resp = await fetch(`/api/sources?${qs}`);
      if (!resp.ok) { const e = new Error(resp.status); e.status = resp.status; throw e; }
      total = +resp.headers.get("X-Total-Count") || 0; r = await resp.json();
    } catch (err) { const l = $("#slist"); if (l) l.innerHTML = `<li><p role="alert">${esc(F(errorText(err)))}</p></li>`; return; }
    if (!$("#slist")) return;
    $("#scount").textContent = X.count(N(total), total);
    if (!total) $("#slist").innerHTML = `<li><p>${esc(F(X.none))}</p></li>`;
    $("#slist").insertAdjacentHTML("beforeend", r.map(item).join(""));
    offset += r.length;
    $("#smore").hidden = offset >= total || !r.length;
  };
  $("#smore").onclick = load;
  await load();
}

function item(r) {
  const t = S.T, X = t.src, want = S.lang === "ar" ? "ar" : "fr";
  const sm = r[`summary_${want}`] || r.summary_fr || r.summary_ar || "";
  const title = r.title || X.kind1[r.doc_kind] || "";
  return `<li><p class="o-meta">${esc(X.kind1[r.doc_kind] || X.kind1.other)}${esc(t.comma)}${esc(X.sources[r.source] || r.source)}${esc(t.comma)}${r.date ? esc(D(r.date)) : esc(X.noDate)}</p>
    <h3 ${law(title)}><a href="#/source/${r.doc_id}">${esc(title)}</a></h3>
    <p class="o-sum" ${law(sm)}>${esc(fx(sm.length > 420 ? sm.slice(0, 420).replace(/\s+\S*$/, "") + " …" : sm))}</p></li>`;
}

export async function renderSource(main, id, p) {
  const t = S.T, X = t.src;
  main.innerHTML = placeholder(8);
  let d;
  try { d = await api(`/api/source/${encodeURIComponent(id)}`); } catch (err) { return errorBox(main, () => renderSource(main, id, p), err); }
  const want = S.lang === "ar" ? "ar" : "fr", sm = d[`summary_${want}`] || d.summary_fr || d.summary_ar || "";
  const pages = d.text_pages || [], page = pages.includes(+p) ? +p : pages[0];
  const title = d.title || X.kind1[d.doc_kind] || "";
  const kp = (d.key_points || []).map((x) => (typeof x === "string" ? x : x.text || x.point || "")).filter(Boolean);
  main.innerHTML = `<section class="page-head"><div class="wrap">
      ${crumbs([[t.crumbHome, "#/"], [X.h1, "#/sources"], [title, ""]])}
      <p class="o-meta">${esc(X.kind1[d.doc_kind] || X.kind1.other)}${esc(t.comma)}${esc(X.sources[d.source] || d.source)}${esc(t.comma)}${d.date ? esc(D(d.date)) : esc(X.noDate)}</p>
      <h1 ${law(title)}>${esc(title)}</h1>
    </div></section>
    <div class="wrap doc-src">
      <details class="kcard" open><summary>${esc(t.card.hShort)}</summary>
        <p class="ai-label">${esc(F(X.aiNote))}</p>
        ${S.lang === "en" && X.frSummary ? `<p class="small muted">${esc(X.frSummary)}</p>` : ""}
        <p class="k-sum" ${law(sm)}>${esc(fx(sm))}</p>
        ${d.outcome ? `<p class="small"><b>${esc(X.outcome)}</b>${esc(S.lang === "fr" ? " : " : ": ")}<span ${law(d.outcome)}>${esc(d.outcome)}</span></p>` : ""}
        ${kp.length ? `<h3>${esc(X.keyPoints)}</h3><ul class="card-l">${kp.map((x) => `<li><p ${law(x)}>${esc(fx(x))}</p></li>`).join("")}</ul>` : ""}
      </details>
      <section class="src-text" aria-labelledby="st-h"><h2 id="st-h">${esc(X.textH)}</h2>
        ${page ? `<div class="v-pager src-pager">${pagerBtn(id, pages, page, -1)}<span>${esc(X.pageOf(N(page), N(d.pages)))}</span>${pagerBtn(id, pages, page, 1)}</div><div class="ocr-box" id="src-page" aria-busy="true"></div>` : `<p>${esc(X.noText)}</p>`}
      </section>
      ${d.url ? `<p class="small"><span>${esc(X.original)}${esc(S.lang === "fr" ? " : " : ": ")}</span><a class="url" href="${esc(d.url)}" rel="noopener noreferrer" dir="ltr">${esc(d.url.replace(/^https?:\/\//, "").slice(0, 70))}</a></p>` : ""}
      <p class="next-links"><a class="go" href="#/sources">${esc(X.back)}</a><a class="go" href="#/texts">${esc(t.foot.find)}</a></p>
    </div>`;
  if (!page) return;
  try {
    const x = await api(`/api/source/${encodeURIComponent(id)}/page/${page}`);
    const box = $("#src-page"); if (!box) return;
    box.removeAttribute("aria-busy");
    box.innerHTML = x.text.trim() ? `<div class="ocr law law-${textLang(x.text)}" ${law(x.text)} tabindex="0" role="region" aria-labelledby="st-h">${esc(x.text)}</div>` : `<p>${esc(X.noText)}</p>`;
  } catch (err) { const box = $("#src-page"); if (box) box.innerHTML = `<p role="alert">${esc(F(errorText(err)))}</p>`; }
}
function pagerBtn(id, pages, page, step) {
  const t = S.T, V = t.v, i = pages.indexOf(page) + step, rtl = t.dir === "rtl";
  const to = pages[i];
  const arrow = (step < 0) !== rtl ? "←" : "→";
  const lbl = step < 0 ? V.prev : V.next;
  return to ? `<a class="btn quiet small" href="#/source/${encodeURIComponent(id)}?p=${to}">${step < 0 ? `<span aria-hidden="true">${arrow}</span> ` : ""}${esc(lbl)}${step > 0 ? ` <span aria-hidden="true">${arrow}</span>` : ""}</a>`
    : `<span class="btn quiet small" aria-disabled="true">${esc(lbl)}</span>`;
}
