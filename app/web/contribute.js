import { esc } from "./fmt.js";
import { CONTACT_EMAIL, isPlaceholder } from "./site.js";
import { COVERAGE } from "./copy.js";
import { lift } from "./explore.js";
import { S, $, F, N, I, getStats, crumbs, errorBox, placeholder, mailHTML, mailtoHref, copyText, vizT } from "./core.js";

export async function renderCoverage(main) {
  main.innerHTML = placeholder(6);
  let st;
  try { st = await getStats(); } catch { return errorBox(main, () => renderCoverage(main)); }
  const t = S.T, C = COVERAGE[S.lang], cov = st.coverage, fr = cov.fr, ar = cov.ar;
  const y0 = fr.per_year[0].year, ay = ar.per_year[0].year;
  const inOther = (e, n) => { const o = cov[e === "fr" ? "ar" : "fr"]; return n >= o.first && n <= o.last && !o.missing.some((m) => m.number === n); };
  const rows = ["fr", "ar"].flatMap((e) => cov[e].missing.map((m) => ({ e, ...m, other: inOther(e, m.number) })));
  const firstMissing = rows.length ? rows[0].number : fr.last;
  main.innerHTML = `<section class="page-head split-head"><div class="wrap">
      <div>${crumbs([[t.crumbHome, "#/"], [t.nav.explore, "#/explore"], [t.foot.cover, ""]])}
        <h1>${esc(C.h1)}</h1>
        <p class="lede">${esc(F(C.lede(N(fr.held), N(fr.expected), y0, N(ar.held), N(ar.expected), I(ar.first), ay)))}</p></div>
      <dl class="held" dir="ltr">
        <div dir="${t.dir}"><dt>${esc(t.fr)}</dt><dd aria-label="${esc(F(`${N(fr.held)} ${C.of(N(fr.expected))}`))}">${esc(N(fr.held))}<small> / ${esc(N(fr.expected))}</small></dd></div>
        <div dir="${t.dir}"><dt>${esc(t.ar)}</dt><dd aria-label="${esc(F(`${N(ar.held)} ${C.of(N(ar.expected))}`))}">${esc(N(ar.held))}<small> / ${esc(N(ar.expected))}</small></dd></div>
      </dl>
    </div></section>

    <section class="band"><div class="wrap">
      <div id="v-cov"></div>
      <h2 style="margin-block-start:var(--s7)" id="missing">${esc(C.listH)}</h2>
      <table class="missing"><thead><tr><th scope="col">${esc(C.thEd)}</th><th scope="col">${esc(C.thNo)}</th><th scope="col">${esc(C.thWhen)}</th><th scope="col"><span class="sr">${esc(C.thAct)}</span></th></tr></thead>
      <tbody>${rows.map((m) => `<tr><td>${esc(t[m.e])}</td><td class="what">${esc(F(C.issue(I(m.number))))}${m.other ? `<br><span class="small muted">${esc(F(C.inOther(t[m.e === "fr" ? "ar" : "fr"])))}</span>` : ""}</td><td class="when">${esc(C.between(m.year_between))}</td>
        <td><a class="go" href="${esc(mailtoHref(t.missingSubject(t.edWord[m.e], m.number)))}">${esc(C.haveIt)}</a></td></tr>`).join("")}</tbody></table>
      ${rows.length && rows.every((m) => m.other) ? `<p style="margin-block-start:var(--s4)">${esc(F(C.allInOther))}</p>` : ""}
      <p class="small muted" style="margin-block-start:var(--s4)">${esc(F(C.beforeAr(I(ar.first), ay)))}</p>
    </div></section>

    <section class="band send" id="send"><div class="wrap">
      <h2>${esc(C.sendH)}</h2>
      <p class="intro">${esc(F(C.sendP))}</p>
      <div class="send-grid">
        <div><h3>${esc(C.aH)}</h3><ul class="check">${C.a.map((x) => `<li>${esc(F(x))}</li>`).join("")}</ul><pre class="tpl">${esc(F(C.aTpl(firstMissing)))}</pre></div>
        <div><h3>${esc(C.bH)}</h3><ul class="check">${C.b.map((x) => `<li>${esc(F(x))}</li>`).join("")}</ul><pre class="tpl">${esc(F(C.bTpl))}</pre></div>
        <div class="mailbox"><p>${esc(F(C.mbP))}</p>
          ${isPlaceholder(CONTACT_EMAIL) ? `<p class="addr"><span class="mail pending">${esc(t.mailPending)}</span></p><p>${esc(F(C.pending))}</p>`
            : `<p class="addr">${mailHTML()}</p><div class="row"><a class="btn" href="${esc(mailtoHref())}">${esc(C.mbWrite)}</a><button class="btn quiet" type="button" id="copy-mail">${esc(C.mbCopy)}</button></div>`}
          <p style="margin-block:var(--s4) 0">${esc(F(C.mbBig))}</p></div>
      </div>
      <div class="dont"><p>${esc(F(C.dont))}</p></div>
    </div></section>

    <section class="band"><div class="wrap">
      <h2>${esc(C.nextH)}</h2>
      <ol class="next">${C.next.map((x) => `<li>${esc(F(x))}</li>`).join("")}</ol>
      <p class="next-links" style="margin-block-start:var(--s7)"><a class="go" href="#/errors">${esc(t.foot.errors)}</a><a class="go" href="#/method">${esc(t.foot.method)}</a><a class="go" href="#/explore">${esc(t.nav.explore)}</a></p>
    </div></section>`;
  if ($("#copy-mail")) $("#copy-mail").onclick = (e) => copyText(CONTACT_EMAIL, e.currentTarget);
  const { renderCoverage: draw } = await import("./viz/coverage.js");
  if ($("#v-cov")) { draw($("#v-cov"), cov, { lang: S.lang, t: vizT(st), from: +st.totals.first_year, to: +st.totals.last_year }); lift(main); }
}
