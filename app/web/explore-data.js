import { esc } from "./fmt.js";
import { S, F, N, crumbs, arCount, pageHead } from "./core.js";

const P = {
  ar: {
    h1: "نظرة أقرب إلى البيانات",
    lede: (n) => `كيف تحيل نصوص الجريدة الرسمية بعضها إلى بعض وكيف يعدّل بعضها بعضا، ومن يصدرها، وإلى أي حد يمكن الوثوق بقراءتنا لها، محسوبة على ${n}.`,
    graph: "شبكة النصوص", change: "كيف تتغير النصوص", issuers: "من يصدرها", quality: "جودة البيانات", classify: "كيف نقترح تصنيفها",
    classifyP: "هذا اقتراح لم يدخل التطبيق بعد: يُعرض هنا لأن قياسه ممكن.",
    pipeH: "كيف بُنيت البيانات",
    pipeP: "رسم يتتبع السلسلة كلها، من ملفات PDF للجريدة الرسمية إلى جواب مُتحقَّق منه. لا يحمل الرسم أرقامًا: الأعداد في هذه الصفحة وفي «الجريدة بالأرقام»، محسوبة من البيانات، ونتائج الاختبارات في ملف README المرفق بالتطبيق.",
    pipeLink: "فتح رسم السلسلة (بالإنجليزية)",
    method: "كل رقم في هذه الصفحة يحسبه برنامج على قواعد بياناتنا عند كل إعادة بناء للإحصاءات، ولا يُكتب أي رقم باليد. والرقمان المأخوذان من فحص يدوي لعينات صغيرة مذكوران على هذا النحو تحت رسميهما.",
    missing: "لم تُحسب هذه الإحصاءات بعد. يجب تشغيل server/build_stats.py.",
  },
  fr: {
    h1: "Les données de plus près",
    lede: (n) => `Comment les textes du Journal officiel se citent et se modifient, qui les émet, et quelle confiance accorder à notre lecture, compté sur ${n} textes.`,
    graph: "Le graphe des textes", change: "Comment les textes changent", issuers: "Qui les émet", quality: "Qualité des données", classify: "Comment nous les classerions",
    classifyP: "Une proposition qui n'est pas encore dans l'application : elle figure ici parce qu'elle se mesure.",
    pipeH: "Comment les données ont été construites",
    pipeP: "Un schéma suit toute la chaîne, des fichiers PDF du Journal officiel jusqu'à une réponse vérifiée. Il ne porte aucun chiffre : les comptes sont sur cette page et sur « Le Journal en chiffres », calculés à partir des données, et les résultats des tests sont dans le fichier README livré avec l'application.",
    pipeLink: "Ouvrir le schéma de la chaîne (en anglais)",
    method: "Chaque nombre de cette page est compté par un programme sur nos bases de données à chaque reconstruction des statistiques ; aucun n'est saisi à la main. Les deux chiffres issus de contrôles manuels sur de petits échantillons l'indiquent sous leur graphique.",
    missing: "Ces statistiques n'ont pas encore été calculées : il faut lancer server/build_stats.py.",
  },
  en: {
    h1: "A closer look at the data",
    lede: (n) => `How the texts of the Gazette cite and change each other, who issues them, and how far our reading of them can be trusted, counted over ${n} texts.`,
    graph: "The graph of texts", change: "How texts change", issuers: "Who issues them", quality: "Data quality", classify: "How we would classify them",
    classifyP: "A proposal that is not in the app yet: it is shown here because it can be measured.",
    pipeH: "How the data was built",
    pipeP: "A diagram follows the whole chain, from the Gazette's PDF files to a checked answer. It carries no figures: the counts are on this page and on \"The Gazette in numbers\", computed from the data, and the test results are in the README file that comes with the app.",
    pipeLink: "Open the diagram of the chain",
    method: "Every number on this page is counted by a program over our databases each time the statistics are rebuilt; none is typed by hand. The two figures that come from hand checks of small samples say so under their chart.",
    missing: "These statistics have not been computed yet: run server/build_stats.py.",
  },
};

function css() {
  const href = "viz/ds.css";
  let l = document.querySelector(`link[rel="stylesheet"][href="${href}"]`);
  if (l && l.sheet) return Promise.resolve();
  if (!l) { l = document.createElement("link"); l.rel = "stylesheet"; l.href = href; document.head.append(l); }
  return new Promise((ok) => { l.addEventListener("load", ok, { once: true }); l.addEventListener("error", ok, { once: true }); setTimeout(ok, 3000); });
}

export async function renderData(main, st) {
  const t = S.T, X = t.ex, p = P[S.lang] || P.en, lang = S.lang;
  const head = (lede) => pageHead(`${crumbs([[t.crumbHome, "#/"], [t.nav.explore, "#/explore"], [p.h1, ""]])}
    <h1>${esc(F(p.h1))}</h1>`, lede ? `<p class="lede">${esc(F(lede))}</p>` : "");
  if (!st.ds) { main.innerHTML = `<div class="ds-page">${head("")}<section class="band"><div class="wrap"><p class="notice warn">${esc(F(p.missing))}</p></div></section></div>`; return; }
  const [, charts] = await Promise.all([css(), import("./viz/dsCharts.js")]);
  const n = st.ds["nodes.total"];
  const nTexts = lang === "ar" ? arCount(n, N(n), ["نص واحد", "نصان", "نصوص", "نصا", "نص"]) : N(n);
  const sec = (id, title, slots, intro = "", tint = false) => `<section class="band${tint ? " tint" : ""}" aria-labelledby="dsh-${id}"><div class="wrap">
    <h2 id="dsh-${id}">${esc(F(title))}</h2>${intro ? `<p class="ds-intro">${esc(F(intro))}</p>` : ""}${slots.map((s) => `<div class="ds-slot" id="ds-slot-${s}"></div>`).join("")}</div></section>`;
  const next = [["numbers", X.numbers], ["life", X.life], ["network", X.network], ["decrees", X.decrees]].map(([k, l]) => [l, `#/explore/${k}`]).concat([[X.cover, "#/coverage"], [t.foot.errors, "#/errors"]]);
  main.innerHTML = `<div class="ds-page">${head(p.lede(nTexts))}
    ${sec("graph", p.graph, ["overview", "degree", "decade", "hubs"])}
    ${sec("change", p.change, ["changes"])}
    ${sec("issuers", p.issuers, ["sectors", "laword"])}
    ${sec("quality", p.quality, ["quality"])}
    ${sec("classify", p.classify, ["proposal"], p.classifyP)}
    <section class="band tint" aria-labelledby="dsh-pipe"><div class="wrap"><h2 id="dsh-pipe">${esc(F(p.pipeH))}</h2>
      <p class="ds-intro ds-pipe">${esc(F(p.pipeP))} <a href="viz/ds-pipeline.svg" target="_blank" rel="noopener"${lang === "en" ? "" : ' hreflang="en"'}>${esc(F(p.pipeLink))}</a></p>
      <p class="ds-method">${esc(F(p.method))}</p></div></section>
    <section class="band"><div class="wrap"><h2>${esc(X.next)}</h2><p class="next-links">${next.map(([l, h]) => `<a class="go" href="${h}">${esc(l)}</a>`).join("")}</p></div></section>
  </div>`;
  const order = [["overview", "renderGraphOverview"], ["degree", "renderDegree"], ["decade", "renderConnectedByDecade"], ["hubs", "renderHubs"], ["changes", "renderChanges"],
    ["sectors", "renderSectors"], ["laword", "renderLawOrd"], ["quality", "renderQuality"], ["proposal", "renderProposal"]];
  for (const [slot, fn] of order) {
    const el = document.getElementById("ds-slot-" + slot);
    if (!el) return;
    try { charts[fn](el, st, { lang }); } catch (e) { console.warn("explore/data", slot, e); el.remove(); }
  }
}
