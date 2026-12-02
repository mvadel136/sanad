import { esc } from "./fmt.js";
import { S, $, F, N, I, AN, getStats, actHref, crumbs, errorBox, placeholder, vizT, lawHTML, pageHead } from "./core.js";

const cut = (s, n = 110) => { s = String(s || ""); return s.length > n ? s.slice(0, n).replace(/\s+\S*$/, "") + " …" : s; };

export async function renderExplore(main, sub) {
  main.innerHTML = placeholder(6);
  let st;
  try { st = await getStats(); } catch { return errorBox(main, () => renderExplore(main, sub)); }
  if (sub === "numbers" || sub === "life" || sub === "decrees") {
    history.replaceState(null, "", `#/explore#${sub}`);
    await explorePage(main, st);
    requestAnimationFrame(() => { const el = document.getElementById(sub); if (el) { el.scrollIntoView({ block: "start" }); el.focus({ preventScroll: true }); } });
    return;
  }
  const page = { "": explorePage, network, data: (m, s) => import("./explore-data.js").then((x) => x.renderData(m, s)) }[sub];
  if (!page) { main.innerHTML = ""; location.replace("#/explore"); return; }
  return page(main, st);
}

function head(t, title, lede, sub) {
  return pageHead(`${crumbs(sub ? [[t.crumbHome, "#/"], [t.nav.explore, "#/explore"], [title, ""]] : [[t.crumbHome, "#/"], [title, ""]])}
    <h1>${esc(title)}</h1>`, `<p class="lede">${esc(F(lede))}</p>`);
}
export function lift(root) {
  for (const h of root.querySelectorAll("h3.viz-title")) { const n = document.createElement("h2"); n.className = h.className; n.textContent = h.textContent; h.replaceWith(n); }
}
function know(t, items) {
  return `<section class="band tint"><div class="wrap"><h2>${esc(t.ex.know)}</h2><ul class="know">${items.map((x) => `<li>${esc(F(x))}</li>`).join("")}</ul></div></section>`;
}
function next(t, here) {
  const all = [["numbers", t.ex.numbers], ["life", t.ex.life], ["network", t.ex.network], ["decrees", t.ex.decrees]].filter(([k]) => k !== here)
    .map(([k, l]) => [l, `#/explore/${k}`]).concat([[t.ex.cover, "#/coverage"], [t.foot.errors, "#/errors"]]);
  return `<section class="band"><div class="wrap"><h2>${esc(t.ex.next)}</h2><p class="next-links">${all.map(([l, h]) => `<a class="go" href="${h}">${esc(l)}</a>`).join("")}</p></div></section>`;
}

function spark(values, w = 300, h = 60, color = "var(--viz-s1)") {
  const mx = Math.max(...values, 1), bw = w / values.length;
  return `<svg class="mini" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" aria-hidden="true" dir="ltr">${values.map((v, i) => { const hh = Math.max(1, (v / mx) * (h - 2)); return `<rect x="${(i * bw + .5).toFixed(1)}" y="${(h - hh).toFixed(1)}" width="${Math.max(1, bw - 1).toFixed(1)}" height="${hh.toFixed(1)}" fill="${color}"/>`; }).join("")}</svg>`;
}
function miniNet(net) {
  const W = net.height, H = net.width;
  const by = Object.fromEntries(net.nodes.map((n) => [n.id, n]));
  const lines = net.edges.filter((e) => by[e.a] && by[e.b]).map((e) => `<line x1="${by[e.a].y}" y1="${by[e.a].x}" x2="${by[e.b].y}" y2="${by[e.b].x}" stroke="${e.kind === "change" ? "var(--nila)" : "var(--viz-edge-ref)"}" stroke-width="${e.kind === "change" ? 1.6 : 1}"/>`).join("");
  const mx = Math.max(...net.nodes.map((n) => n.cited_by || 0), 1);
  const dots = net.nodes.map((n) => `<circle cx="${n.y}" cy="${n.x}" r="${(3 + 9 * Math.sqrt((n.cited_by || 0) / mx)).toFixed(1)}" fill="${n.type === "loi" || n.type === "ordonnance" ? "var(--viz-s1)" : n.type === "décret" ? "var(--viz-s2)" : "var(--viz-s3)"}"/>`).join("");
  return `<svg class="mini net" viewBox="0 0 ${W} ${H}" aria-hidden="true" dir="ltr">${lines}${dots}</svg>`;
}
async function explorePage(main, st) {
  const t = S.T, X = t.ex, V = t.v3, T = st.totals, c = st.coverage, d = st.decree_series;
  const ar0 = c.ar.per_year[0].year, dec = Math.floor(+T.last_year / 10) * 10;
  let carded = null;
  try { carded = (await (await fetch("/api/sources/facets")).json()).carded; } catch {}
  const toc = [["numbers", V.exNumbersH], ["life", V.exLifeH], ["network", V.exNetworkH], ["decrees", V.exDecreesH]];
  const row = (href, title, p, viz = "") => `<li><a href="${href}"><span class="h-t"><h3>${esc(title)}</h3><span class="h-p">${esc(F(p))}</span></span>${viz ? `<span class="h-viz">${viz}</span>` : ""}</a></li>`;
  const top = st.most_cited[0];
  const netLede = top ? X.networkLede(N(T.references), AN(top.type, top.number, top.year), N(top.n)) : X.networkP(N(T.references));
  const kn = (items) => `<ul class="know">${items.map((x) => `<li>${esc(F(x))}</li>`).join("")}</ul>`;
  main.innerHTML = head(t, X.h1, X.lede) +
    `<nav class="ex-toc" aria-label="${esc(V.exToc)}"><div class="wrap"><ul>${toc.map(([id, l]) => `<li><a href="#/explore#${id}">${esc(l)}</a></li>`).join("")}<li><a href="#/explore/network">${esc(V.netShort)}</a></li><li><a href="#/how">${esc(V.howLink)}</a></li><li><a href="#/explore/data">${esc(t.ex2.data)}</a></li></ul></div></nav>
    <section class="band ex-sec" id="numbers" tabindex="-1" aria-labelledby="exh-numbers"><div class="wrap">
      <div class="ex-head"><h2 id="exh-numbers">${esc(V.exNumbersH)}</h2><p class="intro">${esc(F(X.numbersLede(N(T.gazette_pages), T.first_year, T.last_year, N(c.fr.held), N(c.fr.expected), N(c.ar.held), N(c.ar.expected), N(T.other_pages), N(T.other_docs))))}</p></div>
      <div id="v-hero"></div>
      <div class="ex-two"><div id="v-pages"></div><div id="v-texts"></div></div>
      ${kn(X.knowNumbers(ar0, dec))}
    </div></section>
    <section class="band ex-sec" id="life" tabindex="-1" aria-labelledby="exh-life"><div class="wrap">
      <div class="ex-head"><h2 id="exh-life">${esc(V.exLifeH)}</h2><p class="intro">${esc(F(X.lifeLede(N(st.life.acts_changed))))}</p></div>
      <div id="v-changes"></div><p class="small muted measure">${esc(F(X.lifeNote))}</p>
      <div class="viz-pair"><div id="v-arts"></div>
        <div><h3 class="viz-title">${esc(X.mostAmended)}</h3><ol class="ranked">${st.most_amended.map((a) => `<li><span><a href="${actHref(a.act_id)}">${esc(AN(a.type, a.number, a.year))}</a>${a.title ? lawHTML(cut(a.title), "span", "t") : ""}</span><b>${esc(X.times(N(a.n)))}</b></li>`).join("")}</ol></div></div>
      ${kn(X.knowLife)}
    </div></section>
    <section class="band tint ex-sec ex-net" id="network" tabindex="-1" aria-labelledby="exh-network"><div class="wrap">
      <div><h2 id="exh-network">${esc(V.exNetworkH)}</h2><p class="intro">${esc(F(netLede))}</p><p class="intro small">${esc(F(X.networkP(N(T.references))))}</p>
        <p><a class="btn" href="#/explore/network">${esc(V.netOpen(N(st.ds && st.ds["nodes.total"] ? st.ds["nodes.total"] : T.texts_merged)))}</a></p></div>
      <a class="ex-net-pic" href="#/explore/network" aria-label="${esc(V.netShort)}">${miniNet(st.network)}</a>
    </div></section>
    <section class="band ex-sec" id="decrees" tabindex="-1" aria-labelledby="exh-decrees"><div class="wrap">
      <div class="ex-head"><h2 id="exh-decrees">${esc(V.exDecreesH)}</h2><p class="intro">${esc(F(X.decreesLede(N(d.pairs), N(d.different_format), N(d.same_format), d.since)))}</p></div>
      <div class="two-col even">
      <div><p class="intro">${esc(F(X.decreesSig(N(d.signed.number_year.PR), N(d.signed.number_year.PM), N(d.signed.year_number.PM), N(d.signed.year_number.PR), d.signed_since)))}</p>
        <p class="notice warn" style="max-inline-size:36rem"><span>${esc(F(X.decreesCaveat))}</span></p></div>
      <div class="table-scroll"><table class="data"><caption class="viz-title" style="text-align:start;caption-side:top;margin-block-end:var(--s3)">${esc(X.sigTable)}</caption>
        <thead><tr><th scope="col">${esc(X.order)}</th><th scope="col">${esc(X.pr)}</th><th scope="col">${esc(X.pm)}</th></tr></thead>
        <tbody><tr><th scope="row">${esc(X.ny)}</th><td class="n">${esc(N(d.signed.number_year.PR))}</td><td class="n">${esc(N(d.signed.number_year.PM))}</td></tr>
        <tr><th scope="row">${esc(X.yn)}</th><td class="n">${esc(N(d.signed.year_number.PR))}</td><td class="n">${esc(N(d.signed.year_number.PM))}</td></tr></tbody></table></div>
      </div>
      ${kn(X.knowDecrees)}
    </div></section>
    <section class="band ex-more" aria-labelledby="exh-more"><div class="wrap"><h2 id="exh-more">${esc(V.exMoreH)}</h2><ul class="hub">
      ${row("#/explore/network", X.network, X.networkP(N(T.references)))}
      ${row("#/how", V.howLink, V.howP)}
      ${row("#/exercise", V.exLink, V.exP)}
      ${st.ds ? row("#/explore/data", t.ex2.data, t.ex2.dataP) : ""}
      ${row("#/coverage", X.cover, X.coverP(N(c.fr.held), N(c.fr.expected), N(c.ar.held), N(c.ar.expected)))}
      ${row("#/errors", t.foot.errors, t.home.errGo(N(st.findings.confirmed)))}
      ${carded ? row("#/sources", t.nav2.sources, t.ex2.sourcesP(N(carded))) : ""}
    </ul></div></section>`;
  const tt = vizT(st);
  const [{ renderHeroTiles }, { renderPagesByYear, renderTextsByDecade, renderChangesByDecade }, { renderArticlesChanged }] =
    await Promise.all([import("./viz/heroTiles.js"), import("./viz/lawOverTime.js"), import("./viz/ladders.js")]);
  if (!$("#v-hero")) return;
  renderHeroTiles($("#v-hero"), { stats: st }, { lang: S.lang, t: tt, page: "numbers-" + S.lang });
  renderPagesByYear($("#v-pages"), st.pages_by_year, { lang: S.lang, t: tt, still: true, arStart: ar0 });
  renderTextsByDecade($("#v-texts"), st.texts_by_decade, { lang: S.lang, t: tt, still: true });
  renderChangesByDecade($("#v-changes"), st.life.by_decade, { lang: S.lang, t: tt, still: true });
  if (st.articles_changed) renderArticlesChanged($("#v-arts"), st.articles_changed, { lang: S.lang, t: tt, still: true });
}

async function network(main, st) {
  const t = S.T, X = t.ex, V = t.v3, top = st.most_cited[0];
  const name = top ? AN(top.type, top.number, top.year) : "";
  const lede = top ? X.networkLede(N(st.totals.references), name, N(top.n)) : X.networkP(N(st.totals.references));
  main.innerHTML = head(t, X.network, lede, true) +
    `<section class="band net-band"><div class="wrap" id="v-netfull"></div></section>
     <section class="band"><div class="wrap viz-pair"><div id="v-cited"></div>
       <div><h3 class="viz-title">${esc(X.mostCited)}</h3><ol class="ranked">${st.most_cited.map((a) => `<li><span><a href="${actHref(a.act_id)}">${esc(AN(a.type, a.number, a.year))}</a>${a.title ? lawHTML(cut(a.title), "span", "t") : ""}</span><b>${esc(X.citedN(N(a.n)))}</b></li>`).join("")}</ol></div></div></section>` +
    know(t, V.knowNetFull) + next(t, "network");
  netCss();
  const tt = vizT(st);
  const [{ mountNetworkFull }, { NETFULL }, { renderCitedLadder }] = await Promise.all([import("./viz/netFull.js"), import("./viz/netFullStrings.js"), import("./viz/ladders.js")]);
  if (!$("#v-netfull")) return;
  await mountNetworkFull($("#v-netfull"), { lang: S.lang, dir: S.T.dir, href: (id) => actHref(id), t: NETFULL[S.lang] });
  if (st.cited && $("#v-cited")) renderCitedLadder($("#v-cited"), st.cited, { lang: S.lang, t: tt, still: true });
  lift(main);
}
function netCss() {
  if (document.querySelector('link[href="viz/netFull.css"]')) return;
  const l = document.createElement("link"); l.rel = "stylesheet"; l.href = "viz/netFull.css"; document.head.append(l);
}

