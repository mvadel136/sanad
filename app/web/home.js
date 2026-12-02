import { esc, textLang, frFix } from "./fmt.js";
import { S, $, F, N, I, D, AN, api, getStats, getLandmarks, imgURL, pageHref, actHref, sourceText, statusChip, enNote, reduced } from "./core.js";
import { go, findingPair, wireAsk, modeTag, kindsLabel } from "./app.js";

const CHAIN = { fr: { act: "fr:loi:17-2004", art: 39, hl: { l: 10.5, t: 19.4, w: 79, h: 12.6 } }, ar: { act: "ar:loi:17-2004", art: 39, hl: { l: 48.5, t: 76.6, w: 31.5, h: 13.2 } } };
const EXAMPLE_ERROR = "décret 3-2021";
const LOCAL = {
  ar: { ed: { fr: "الطبعة الفرنسية", ar: "الطبعة العربية" }, no: (n) => `العدد ${n}`, and: " و", sep: "، ", between: (a, b) => `${a} أو ${b}`, none: "لا ينقص شيء" },
  fr: { ed: { fr: "Édition française", ar: "Édition arabe" }, no: (n) => `n° ${n}`, and: " et ", sep: ", ", between: (a, b) => `${a} ou ${b}`, none: "rien ne manque" },
  en: { ed: { fr: "French edition", ar: "Arabic edition" }, no: (n) => `no. ${n}`, and: " and ", sep: ", ", between: (a, b) => `${a} or ${b}`, none: "nothing is missing" },
};
const issueNo = (s) => String(s).replace(/^0+(?=\d)/, "");

let actCache = {}, findCache = null, prepCache = null;

export async function renderHome(main) {
  const t = S.T, H = t.home;
  const [st, lm] = await Promise.all([getStats().catch(() => null), getLandmarks().catch(() => null)]);
  const y0 = st ? st.totals.first_year : "", y1 = st ? st.totals.last_year : "";
  const q = H.chainQ, ql = textLang(q);
  main.innerHTML = `<div class="home">
  <section class="hero"><div class="wrap">
    <div class="hero-text">
      ${dateline(st, lm)}
      <h1>${esc(F(H.h1))}</h1>
      <p class="lede">${esc(F(H.lede(y0, y1)))}</p>
      <form class="ask" role="search" id="askform" novalidate><label class="sr" for="q">${esc(H.askLabel)}</label>
        <input id="q" type="search" dir="auto" enterkeyhint="search" autocomplete="off" placeholder="${esc(H.askPh)}" minlength="2" aria-describedby="q-err"><button class="btn" type="submit">${esc(t.search)}</button><p class="field-err" id="q-err" role="alert" hidden></p></form>
      <ul class="examples" id="examples"><li>${esc(F(H.eg))}</li></ul>
      ${enNote()}
    </div>
    <figure class="chain" id="chain" aria-labelledby="chain-cap">
      <p class="q"><span class="sr">${esc(F(`${H.qLabel}${S.lang === "fr" ? " :" : ":"}`))} </span><span lang="${ql}" dir="auto">${esc(ql === "fr" ? frFix(`« ${q} »`) : `«${q}»`)}</span>${H.chainGloss ? `<span class="gloss" lang="en">${esc(H.chainGloss)}</span>` : ""}</p>
      <div class="art"><span class="sr">${esc(F(`${H.artLabel}${S.lang === "fr" ? " :" : ":"}`))} </span><p class="aref" id="chain-ref"></p><blockquote id="chain-quote"></blockquote><span id="chain-status"></span></div>
      <div class="eds" dir="ltr">
        <div class="ed ed-fr"><a class="sheet" id="sheet-fr" href="#/"><span class="pg"><img id="pgimg" alt="" decoding="async"><span class="hl" id="hl-fr"></span></span></a><p class="ed-cap" dir="${t.dir}" id="cap-fr"></p></div>
        <div class="ed ed-ar"><a class="sheet" id="sheet-ar" href="#/"><span class="pg"><img id="pgimg-ar" alt="" decoding="async"><span class="hl" id="hl-ar"></span></span></a><p class="ed-cap" dir="${t.dir}" id="cap-ar"></p></div>
      </div>
      <figcaption id="chain-cap">${esc(F(H.chainCap))} <span id="chain-src"></span></figcaption>
      <svg class="thread" aria-hidden="true"><path class="seam"/><path class="t1"/><path class="t2"/><path class="t3"/><rect class="n1" width="8" height="8"/><rect class="n2" width="8" height="8"/><rect class="n3" width="8" height="8"/><rect class="n4" width="8" height="8"/></svg>
    </figure>
  </div></section>

  <section class="band archive"><div class="wrap">
    <h2>${esc(H.numH)}</h2>
    ${fronts(lm)}
    <div class="arch-ledger">
      ${st ? `<ul class="ledger">
        <li><span>${esc(H.k.gazette)}</span><b>${esc(N(st.totals.gazette_pages))}</b></li>
        <li><span>${esc(H.k.other(N(st.totals.other_docs)))}</span><b>${esc(N(st.totals.other_pages))}</b></li>
        <li><span>${esc(H.k.texts)}</span><b>${esc(N(st.totals.texts_merged))}</b></li>
        <li><span>${esc(H.k.articles)}</span><b>${esc(N(st.totals.articles))}</b></li>
        <li><span>${esc(H.k.twins)}</span><b>${esc(N(st.totals.twins))}</b></li>
        <li><span>${esc(H.k.refs)}</span><b>${esc(N(st.totals.references))}</b></li></ul>` : ""}
      <p class="arch-go"><a class="go" href="#/explore#numbers">${esc(H.numGo)}</a></p>
    </div>
    <div class="missing"><h3>${esc(F(H.covH))}</h3>${st ? `<p>${esc(F(missingSentence(st.coverage)))}</p>` : ""}<a class="btn quiet" href="#/coverage">${esc(H.covGo)}</a></div>
  </div></section>

  <section class="band life-band"><div class="wrap two-col">
    <div><h2>${esc(H.lifeH)}</h2><p class="intro">${esc(F(H.lifeP))}</p><a class="go" href="${actHref(CHAIN[S.lang === "ar" ? "ar" : "fr"].act)}">${esc(H.lifeGo)}</a></div>
    <div><p class="eg" id="life-act"></p><ol class="lifeline" id="lifeline"></ol>
      ${st ? `<p class="life-stats">${esc(F(H.lifeStats(N(st.life.kinds.amends), N(st.life.kinds.completes), N(st.life.kinds.repeals), N(st.life.kinds.repeals_contrary), N(st.life.acts_changed), N(st.life.articles_changed))))}</p>` : ""}</div>
  </div></section>

  <section class="band err-band"><div class="wrap two-col">
    <div><h2>${esc(H.errH)}</h2>${st ? `<p class="intro">${esc(F(H.errP(N(st.findings.confirmed), N(st.findings.kinds.same_act_different_date), N(st.findings.kinds.same_number_different_acts), N(st.findings.kinds.unsure || 0))) + (st.findings.kinds.same_article_different_amount ? " " + t.err2.amount(N(st.findings.kinds.same_article_different_amount), st.findings.kinds.same_article_different_amount) : "") + (st.findings.kinds.same_sentence_words_digits_differ ? " " + t.err2.words(N(st.findings.kinds.same_sentence_words_digits_differ), st.findings.kinds.same_sentence_words_digits_differ) : ""))}</p>` : ""}
      <div class="links-row">${st ? `<a class="go" href="#/errors">${esc(H.errGo(N(st.findings.confirmed)))}</a>` : ""}<a class="go" href="#/explore#decrees">${esc(H.seriesGo)}</a></div></div>
    <div id="home-err">${st ? `<p class="intro small series">${esc(F(H.series(N(st.decree_series.pairs))))}</p>` : ""}</div>
  </div></section>

  <section class="band band-nila ways-band"><div class="wrap">
    <h2>${esc(H.waysH)}</h2>
    <div class="ways">
      <div><h3>${esc(H.w1h)}</h3><p>${esc(F(H.w1p))}</p><ul><li><a class="go" href="#/ask">${esc(H.w1a)}</a></li><li><a class="go" href="#/glossary">${esc(H.w1b)}</a></li></ul></div>
      <div><h3>${esc(H.w2h)}</h3><p>${esc(F(H.w2p))}</p><ul><li><a class="go" href="#/texts">${esc(H.w2a)}</a></li><li><a class="go" href="#/texts#browse">${esc(H.w2b)}</a></li><li><a class="go" href="#/method">${esc(H.w2c)}</a></li></ul></div>
      <div><h3>${esc(H.w3h)}</h3><p>${esc(F(H.w3p))}</p><ul><li><a class="go" href="#/for-institutions">${esc(H.w3a)}</a></li><li><a class="go" href="#/errors">${esc(H.w3b)}</a></li><li><a class="go" href="#/coverage">${esc(H.w3c)}</a></li></ul></div>
    </div>
    <p class="ways-pd">${esc(F(H.i3))}</p>
  </div></section>
  </div>`;

  wireAsk($("#askform"));
  fillExamples();
  fillChain();
  fillError();
}

function dateline(st, lm) {
  const H = S.T.home, ed = S.lang === "ar" ? "ar" : "fr";
  const a = lm && lm.fr && lm.fr.first, b = lm && lm[ed] && lm[ed].last;
  const years = st && st.coverage && st.coverage.fr && st.coverage.fr.per_year ? st.coverage.fr.per_year.length : 0;
  if (!a || !b || !years) return "";
  const cell = (big, small, cls = "") => `<span class="dl-c${cls}"><b>${esc(big)}</b><span>${esc(small)}</span></span>`;
  return `<p class="dateline">${cell(F(H.spanFrom(I(issueNo(a.issue)))), D(a.date))}${cell(N(years), H.spanYears(years), " mid")}${cell(F(H.spanTo(I(issueNo(b.issue)))), D(b.date))}</p>`;
}

function fronts(lm) {
  if (!lm || !lm.fr || !lm.ar) return "";
  const t = S.T, H = t.home, ed = S.lang === "ar" ? "ar" : "fr";
  const items = [[lm.fr.first, H.fronts.first], [lm.ar.first, H.fronts.firstAr], [lm[ed].last, H.fronts.last]];
  return `<ol class="fronts">${items.map(([x, label]) => {
    const src = { file: x.file, page: 1, issue: issueNo(x.issue), pub_date: x.date };
    return `<li><a class="front" href="${pageHref(x.file, 1)}" aria-label="${esc(`${label}. ${t.seePage}: ${sourceText(src)}`)}"><img src="${imgURL(x.file, 1, 480)}" alt="" loading="lazy" decoding="async"></a>
      <p><b>${esc(label)}</b><span>${esc(F(H.frontCap(I(issueNo(x.issue)), D(x.date))))}</span></p></li>`;
  }).join("")}</ol>`;
}

function missingSentence(cov) {
  const L = LOCAL[S.lang];
  const part = (e) => {
    const m = cov[e].missing;
    if (!m.length) return `${L.ed[e]}${S.lang === "fr" ? " : " : ": "}${L.none}`;
    const items = m.map((x) => `${L.no(I(x.number))} (${x.year_between.length > 1 ? L.between(x.year_between[0], x.year_between[1]) : x.year_between[0]})`);
    const list = items.length > 1 ? items.slice(0, -1).join(L.sep) + L.and + items[items.length - 1] : items[0];
    return `${L.ed[e]}${S.lang === "fr" ? " : " : ": "}${list}.`;
  };
  return `${part("fr")} ${part("ar")}`;
}

async function fillExamples() {
  const H = S.T.home;
  const ul = $("#examples"); if (!ul) return;
  const items = [[H.chainQ, "texts"], [S.lang === "ar" ? "القانون 2017-020" : "Loi 2017-020", ""]];
  try {
    prepCache = prepCache || (await api("/api/suggest?by=subject"));
    const p = prepCache["finances-controle"] || prepCache["donnees-personnelles"];
    const q = p && (p[S.lang === "ar" ? "ar" : "fr"][0] || p.fr[0]);
    if (q) items.push([q, "prepared"]);
  } catch {}
  if (!$("#examples")) return;
  ul.insertAdjacentHTML("beforeend", items.map(([q, mk]) => `<li><a href="#/ask?q=${encodeURIComponent(q)}" lang="${textLang(q)}" dir="auto">${esc(textLang(q) === "fr" ? frFix(q) : q.replace(/(\d{4}-\d{3})/, "⁦$1⁩"))}</a>${mk ? " " + modeTag(mk) : ""}</li>`).join(""));
}

const getAct = (id) => (actCache[id] = actCache[id] || api(`/api/act/${encodeURIComponent(id)}`).catch((e) => { delete actCache[id]; throw e; }));
const art39 = (act, no) => { const c = (act.articles || []).filter((a) => a.no === no); return c.find((a) => /maternit|الأمومة/i.test(a.text)) || c[0]; };

async function fillChain() {
  const t = S.T, H = t.home, ed = S.lang === "ar" ? "ar" : "fr";
  let fr, ar;
  try { [fr, ar] = await Promise.all([getAct(CHAIN.fr.act), getAct(CHAIN.ar.act)]); } catch { return; }
  const fig = $("#chain"); if (!fig) return;
  const by = { fr, ar }, act = by[ed], art = art39(act, CHAIN[ed].art);
  $("#chain-ref").textContent = `${H.lifeAct(AN(act.type, act.number, act.year))}${S.lang === "ar" ? "، المادة " : ", article "}${art ? art.no : ""}`;
  if (art) {
    let body = art.text.replace(art.label || "", "").split("\n").slice(1).join(" ").replace(/\s+/g, " ").trim();
    const k = body.search(/\(\d/);
    if (k > 120) {
      const head = body.slice(0, k);
      const subj = [...head.matchAll(/(?:^|\s)((?:toute?|chaque) )/gi)].pop();
      const cut = Math.max(head.lastIndexOf(". "), head.lastIndexOf("; "), head.lastIndexOf("، "));
      body = "… " + (subj && k - subj.index < 160 ? body.slice(subj.index).trimStart() : cut > 0 ? body.slice(cut + 2) : body.slice(k - 90).replace(/^\S*\s+/, ""));
    }
    const max = textLang(body) === "ar" ? 160 : 190;
    const dot = body.indexOf(". ", 100);
    if (dot > 0 && dot < max + 30) body = body.slice(0, dot + 1);
    else if (body.length > max) body = body.slice(0, max).replace(/\s+\S*$/, "") + " …";
    const q = $("#chain-quote"), l = textLang(body);
    q.className = `law-${l}`; q.lang = l; q.dir = l === "ar" ? "rtl" : "ltr";
    q.textContent = l === "fr" ? frFix(`« ${body} »`) : `«${body}»`;
  }
  $("#chain-status").innerHTML = statusChip(act.status, null);
  $("#chain-src").textContent = act.issue ? F(t.published(I(act.issue), act.pub_date ? D(act.pub_date) : "")) + "." : "";
  const imgs = [];
  for (const e of ["fr", "ar"]) {
    const a = by[e], ae = art39(a, CHAIN[e].art), page = ae && ae.page ? ae.page : a.page;
    const src = { file: a.file, page, issue: a.issue, pub_date: a.pub_date };
    const sheet = $(`#sheet-${e}`); sheet.href = pageHref(a.file, page); sheet.setAttribute("aria-label", `${t.seePage}: ${sourceText(src)}`);
    $(`#cap-${e}`).innerHTML = `<b>${esc(e === "fr" ? t.fr : t.ar)}</b>${esc(t.comma)}${esc(t.pageOfFile(N(page)))}`;
    const hl = CHAIN[e].hl;
    Object.assign($(`#hl-${e}`).style, { left: hl.l + "%", top: hl.t + "%", width: hl.w + "%", height: hl.h + "%" });
    const img = $(e === "fr" ? "#pgimg" : "#pgimg-ar"); img.src = imgURL(a.file, page, 1000); imgs.push(img);
  }
  fillLife(act);
  await Promise.all(imgs.map((i) => i.decode().catch(() => {})));
  if (!$("#chain")) return;
  layout();
  fig.classList.add("ready");
  if (!reduced()) { const io = new IntersectionObserver((es) => { if (es.some((x) => x.isIntersecting)) { io.disconnect(); fig.classList.add("play"); } }, { threshold: 0.35 }); io.observe(fig); }
  if (!window.__chainResize) { window.__chainResize = true; addEventListener("resize", () => { const f = $("#chain"); if (f && f.classList.contains("ready")) layout(); }); }
}

function layout() {
  const fig = $("#chain"); if (!fig) return;
  const rtl = document.dir === "rtl", box = fig.getBoundingClientRect();
  const R = (el) => { const r = el.getBoundingClientRect(); return { l: r.left - box.left, r: r.right - box.left, t: r.top - box.top, b: r.bottom - box.top, w: r.width, h: r.height }; };
  const q = R(fig.querySelector(".q")), art = R(fig.querySelector(".art"));
  const sF = R($("#sheet-fr")), sA = R($("#sheet-ar")), hF = R($("#hl-fr")), hA = R($("#hl-ar"));
  const cut = (parseFloat(getComputedStyle(fig).getPropertyValue("--cut")) || 0) / 100 * sF.w;
  const xF = (y) => sF.r - cut * (y - sF.t) / sF.h, xA = (y) => sA.l + cut - cut * (y - sA.t) / sA.h, xs = (y) => (xF(y) + xA(y)) / 2;
  const yTop = Math.min(sF.t, sA.t), yBot = Math.max(sF.b, sA.b);
  const lane = rtl ? box.width - 7 : 7;
  const y1 = q.t + q.h / 2, y2 = art.t + 18, y0 = (art.b + yTop) / 2;
  const yF = hF.t + hF.h / 2, yA = hA.t + hA.h / 2;
  const svg = fig.querySelector("svg.thread"), P = (c) => svg.querySelector(c);
  P(".seam").setAttribute("d", `M${xs(yTop)} ${yTop} L${xs(yBot)} ${yBot}`);
  P(".t1").setAttribute("d", `M${lane} ${y1} V${y2}`);
  P(".t2").setAttribute("d", `M${lane} ${y2} V${y0} H${xs(yTop)} V${yTop} L${xs(yF)} ${yF} H${hF.r}`);
  P(".t3").setAttribute("d", `M${xs(yF)} ${yF} L${xs(yA)} ${yA} H${hA.l}`);
  for (const c of [".t1", ".t2", ".t3"]) { const p = P(c), L = p.getTotalLength(); p.style.strokeDasharray = L; p.style.setProperty("--len", L); }
  [[lane, y1], [lane, y2], [hF.r, yF], [hA.l, yA]].forEach(([x, y], i) => { const r = P(`.n${i + 1}`); r.setAttribute("x", x - 4); r.setAttribute("y", y - 4); r.setAttribute("transform", `rotate(45 ${x} ${y})`); });
}

async function fillLife(act) {
  const t = S.T, H = t.home;
  const ol = $("#lifeline"); if (!ol) return;
  const { groupLife } = await import("./viz/actLife.js");
  if (!$("#life-act")) return;
  const groups = groupLife(act);
  $("#life-act").textContent = H.lifeAct(AN(act.type, act.number, act.year));
  const y = (iso) => (iso ? iso.slice(0, 4) : t.noDate);
  const cls = (g) => (g.main === "repeals" ? "re" : "am");
  const arts = (g) => { const a = [...g.arts.keys()]; const iso = (x) => (S.lang === "ar" ? `⁦${x}⁩` : x); return a.length ? H.lifeArts(a.length > 4 ? a.slice(0, 4).map(iso).join(t.comma) + " …" : a.map(iso).join(t.comma)) : ""; };
  ol.innerHTML = `<li class="pub"><span class="mk"></span><b>${esc(y(act.date))}</b><span>${esc(t.ev.dated)}</span></li>` +
    (act.pub_date ? `<li class="pub"><span class="mk"></span><b>${esc(y(act.pub_date))}</b><span>${esc(F(t.evPublished(I(act.issue), "")))}</span></li>` : "") +
    groups.slice(-4).map((g) => `<li class="${cls(g)}"><span class="mk"></span><b>${esc(g.date.slice(0, 4))}</b><span>${esc(kindsLabel(g))}</span><em><a href="${actHref(g.ids.fr || g.ids.ar)}">${esc(AN(g.type, g.number, g.year))}</a></em>${arts(g) ? `<em>${esc(arts(g))}</em>` : ""}</li>`).join("") +
    `<li class="now"><span class="mk"></span><b>${esc(t.today)}</b><span>${esc(t.status[act.status] || "")}</span></li>`;
}

async function fillError() {
  const H = S.T.home;
  try { findCache = findCache || (await api("/api/findings")); } catch { return; }
  const box = $("#home-err"); if (!box) return;
  const f = findCache.find((x) => x.subject === EXAMPLE_ERROR) || findCache.find((x) => x.check === "C1_fr_ar_date");
  if (!f) return;
  const [type, nr] = f.subject.split(" "); const [nu, yr] = nr.split("-");
  box.insertAdjacentHTML("afterbegin", `<p class="eg">${esc(F(H.errEg(AN(type, nu, yr))))}</p>${findingPair(f)}`);
  box.onclick = (e) => { const b = e.target.closest("[data-page]"); if (b) { const [fl, p] = b.dataset.page.split("|"); go(`/page/${encodeURIComponent(fl)}/${p}`); } };
}
