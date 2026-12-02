import { esc } from "./fmt.js";
import { APP_VERSION } from "./site.js";
import { METHOD, LEGAL } from "./copy.js";
import { S, F, N, D, getStats, crumbs, errorBox, placeholder, mailHTML, publisherHTML, pageHead } from "./core.js";

export function docPage(main, { h1, lede, toc, s }, after = "") {
  const t = S.T;
  const tocItems = s.map(([id, h]) => `<li><a href="#/${location.hash.split("/")[1].split(/[?#]/)[0]}#${id}">${esc(F(h))}</a></li>`).join("");
  main.innerHTML = `${pageHead(`${crumbs([[t.crumbHome, "#/"], [h1, ""]])}<h1>${esc(h1)}</h1>`, lede ? `<p class="lede">${esc(F(lede))}</p>` : "")}
    <div class="wrap doc">
      <nav class="doc-toc" aria-labelledby="toc-h"><h2 id="toc-h">${esc(toc)}</h2><ol>${tocItems}</ol></nav>
      <div class="doc-body">
        <details class="toc-m"><summary>${esc(toc)}</summary><ol>${tocItems}</ol></details>
        ${s.map(([id, h, paras]) => `<section aria-labelledby="${id}"><h2 id="${id}">${esc(F(h))}</h2>${paras.length > 2 && id === "limits" ? `<ul>${paras.map((p) => `<li>${F(p)}</li>`).join("")}</ul>` : paras.map((p) => (/^<(ul|ol|dl|table)\b/.test(p) ? p : /<(ul|ol)\b/.test(p) ? `<div class="p-list">${F(p)}</div>` : `<p>${F(p)}</p>`)).join("")}</section>`).join("")}
        ${after}
      </div>
    </div>`;
}

export async function renderMethod(main) {
  main.innerHTML = placeholder(6);
  let st;
  try { st = await getStats(); } catch { return errorBox(main, () => renderMethod(main)); }
  const T = st.totals, c = st.coverage, f = st.findings;
  const V = { gp: N(T.gazette_pages), gf: N(T.gazette_files), op: N(T.other_pages), od: N(T.other_docs), y0: T.first_year, y1: T.last_year,
    acts: N(T.acts), merged: N(T.texts_merged), articles: N(T.articles), twins: N(T.twins),
    checked: N(f.checked), confirmed: N(f.confirmed), rejected: N(f.rejected), unclear: N(f.unclear),
    arY0: c.ar.per_year[0].year, frMiss: N(c.fr.missing.length), arMiss: N(c.ar.missing.length) };
  const page = METHOD[S.lang](V);
  page.s = page.s.map(([id, h, ps]) => [id, h, ps.map((p) => esc(p))]);
  const t = S.T;
  docPage(main, page, `<p class="next-links" style="padding-block:var(--s5)"><a class="go" href="#/how">${esc(t.v3.howLink)}</a><a class="go" href="#/legal">${esc(t.foot.legal)}</a><a class="go" href="#/glossary">${esc(t.foot.gloss)}</a><a class="go" href="#/errors">${esc(t.foot.errors)}</a><a class="go" href="#/coverage">${esc(t.foot.cover)}</a></p>`);
}

export function renderLegal(main) {
  const page = LEGAL[S.lang](mailHTML(), publisherHTML());
  const t = S.T;
  docPage(main, page, `<p class="next-links" style="padding-block:var(--s5)"><a class="go" href="#/method">${esc(t.foot.method)}</a><a class="go" href="#/for-institutions">${esc(t.foot.inst)}</a></p>`);
}

export async function renderAbout(main) {
  main.innerHTML = placeholder(6);
  let st;
  try { st = await getStats(); } catch { return errorBox(main, () => renderAbout(main)); }
  const t = S.T, T = st.totals;
  const page = t.v3.about({ y0: T.first_year, y1: T.last_year, date: st.generated ? esc(D(st.generated)) : "", v: esc(APP_VERSION), P: publisherHTML(), M: mailHTML() });
  docPage(main, page, `<p class="next-links" style="padding-block:var(--s5)"><a class="go" href="#/method">${esc(t.foot.method)}</a><a class="go" href="#/legal">${esc(t.foot.legal)}</a><a class="go" href="#/glossary">${esc(t.foot.gloss)}</a></p>`);
}
