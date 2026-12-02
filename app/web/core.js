import { STR } from "./i18n.js";
import { esc, fmtNum, fmtDate, actName, frFix, issueOf, edLang, isGazette, textLang, ltr } from "./fmt.js";
import { CONTACT_EMAIL, PUBLISHER_NAME, isPlaceholder } from "./site.js";

export const S = { lang: "ar", T: STR.ar, stats: null, lastQ: null };
try { const l = localStorage.getItem("sanad.lang"); if (STR[l]) { S.lang = l; S.T = STR[l]; } } catch {}

export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const reduced = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
export const isPhone = () => matchMedia("(max-width: 63.99rem)").matches;

export const F = (s) => (S.lang === "fr" ? frFix(s) : s);
export const N = (v) => (v == null ? "" : S.lang === "ar" ? ltr(fmtNum(v, "ar")) : fmtNum(v, S.lang));
export const I = (v) => (S.lang === "ar" ? ltr(v) : String(v));
export const D = (iso) => fmtDate(iso, S.lang);
export const AN = (type, number, year) => actName(type, number, year, S.lang);

export async function api(path) {
  let r;
  try { r = await fetch(path); } catch (e) { const err = new Error(`network ${path}`); err.network = true; throw err; }
  if (!r.ok) { const err = new Error(`${r.status} ${path}`); err.status = r.status; try { err.body = await r.json(); } catch {} throw err; }
  return r.json();
}
export function errorText(err) {
  const T = S.T;
  if (!err || err.network || !err.status) return T.error;
  if (err.status === 404) return T.notFound;
  return T.serverError(err.status);
}
export async function getStats() {
  if (!S.stats) S.stats = await api("/api/stats");
  return S.stats;
}
export async function getLandmarks() {
  if (!S.marks) S.marks = await api("/api/issues/landmarks");
  return S.marks;
}
export const imgURL = (f, p, w = 1000) => `/api/img/${encodeURIComponent(f)}/${p}.webp?w=${w}`;
export const pageHref = (f, p) => `#/page/${encodeURIComponent(f)}/${p}`;
export const actHref = (id, on) => `#/act/${encodeURIComponent(id)}${on ? "?on=" + on : ""}`;

export function sourceText({ file, page, issue, pub_date, type, name, kb, lang }) {
  const T = S.T;
  if (type && type !== "gazette") return T.srcLabel(type, name || "", page ? N(page) : "", kb, lang);
  if (!isGazette(file)) return T.srcLabel("doc", docName(file || ""), page ? N(page) : "");
  return T.source(I(issue || issueOf(file)), pub_date ? D(pub_date) : "", N(page), T.edWord[edLang(file)]);
}
export const docName = (f) => String(f).replace(/\.(pdf|txt|json|md)$/i, "").replace(/^\d{10,14}-/, "").replace(/^\d{1,3}_/, "").replace(/[_ ](Fr|FR|Ar|AR)$/, "").replace(/_+/g, " ").replace(/(?<=[A-Za-z])-(?=[A-Za-z])/g, " ").trim();

export function statusChip(status, on) {
  const T = S.T;
  const when = on ? T.statusOn(D(on)) : T.statusToday;
  return `<span class="status ${esc(status)}">${esc(T.status[status] || status)} <small>${esc(when)}</small></span>`;
}

export const isoNums = (html) => html.replace(/(\d+(?:\s?[-–\/.]\s?\d+)+)/g, '<span class="num">$1</span>');
export function lawHTML(text, tag = "p", extra = "") {
  const l = textLang(text);
  const body = l === "fr" ? frFix(esc(text)) : isoNums(esc(text));
  return `<${tag} class="law law-${l} ${extra}" lang="${l}" dir="${l === "ar" ? "rtl" : "ltr"}">${body}</${tag}>`;
}

export const mailPending = () => isPlaceholder(CONTACT_EMAIL);
export function mailtoHref(subject = "", body = "") {
  const q = [subject && `subject=${encodeURIComponent(subject)}`, body && `body=${encodeURIComponent(body)}`].filter(Boolean).join("&");
  return `mailto:${mailPending() ? "" : CONTACT_EMAIL}${q ? "?" + q : ""}`;
}
export function mailHTML(subject = "", body = "") {
  if (mailPending()) return `<a class="mail pending" href="#/coverage#send">${esc(S.T.mailPending)}</a>`;
  return `<a class="mail" href="${esc(mailtoHref(subject, body))}">${esc(CONTACT_EMAIL)}</a>`;
}
export function publisherHTML() {
  return isPlaceholder(PUBLISHER_NAME) ? `<span class="pending">${esc(S.T.publisherPending)}</span>` : `<b>${esc(PUBLISHER_NAME)}</b>`;
}

export function list(items, conj = true, lang = S.lang) {
  const L = items.map(String);
  if (L.length < 2) return L.join("");
  const sep = lang === "ar" ? "، " : ", ";
  if (!conj) return L.join(sep);
  const and = lang === "ar" ? " و" : lang === "fr" ? " et " : " and ";
  return L.slice(0, -1).join(sep) + and + L[L.length - 1];
}
export function arCount(n, shown, [one, two, few, many, hundred]) {
  const v = Math.abs(Math.round(+n)), r = v % 100;
  if (v === 1) return one;
  if (v === 2) return two;
  if (r >= 3 && r <= 10) return `${shown} ${few}`;
  if (v > 2 && r <= 2 && hundred) return `${shown} ${hundred}`;
  return `${shown} ${many}`;
}
export function artList(arts) {
  const nos = arts.map((a) => (a.no != null ? String(a.no) : String(a.label || "").replace(/^(article|art\.?|المادة)\s*/i, "").replace(/[\s:.]+$/, ""))).filter(Boolean);
  if (!nos.length) return "";
  const nums = nos.map((x) => (S.lang === "ar" ? ltr(x) : x));
  const body = list(nums);
  if (S.lang === "ar") return nos.length === 1 ? `المادة ${body}` : nos.length === 2 ? `المادتان ${body}` : `المواد ${body}`;
  return `${nos.length === 1 ? (S.lang === "fr" ? "article" : "article") : "articles"} ${body}`;
}

const MONTHS = { ar: ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"],
  fr: ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"],
  en: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"] };
export function dateFields(id, iso, legend) {
  const T = S.T, [y, m, d] = String(iso || "").split("-");
  return `<fieldset class="date-f" id="${id}"><legend>${esc(legend)}</legend><div class="dmy">
    <span class="field"><label for="${id}-d">${esc(T.dateParts[0])}</label><input id="${id}-d" inputmode="numeric" pattern="[0-9]*" maxlength="2" autocomplete="off" dir="ltr" value="${esc(d ? String(+d) : "")}"></span>
    <span class="field"><label for="${id}-m">${esc(T.dateParts[1])}</label><select id="${id}-m"><option value=""></option>${MONTHS[S.lang].map((n, i) => `<option value="${i + 1}" ${+m === i + 1 ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></span>
    <span class="field"><label for="${id}-y">${esc(T.dateParts[2])}</label><input id="${id}-y" inputmode="numeric" pattern="[0-9]*" maxlength="4" autocomplete="off" dir="ltr" value="${esc(y || "")}"></span>
  </div><p class="date-err" id="${id}-err" role="alert" hidden></p></fieldset>`;
}
export function readDate(id) {
  const T = S.T, root = document.getElementById(id), err = document.getElementById(id + "-err");
  const d = +document.getElementById(id + "-d").value, m = +document.getElementById(id + "-m").value, y = +document.getElementById(id + "-y").value;
  const today = new Date().toISOString().slice(0, 10);
  const dt = new Date(Date.UTC(y, m - 1, d));
  const iso = y && m && d ? `${String(y).padStart(4, "0")}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}` : "";
  const y0 = +(S.stats && S.stats.totals.first_year) || 0;
  let msg = "";
  if (!d || !m || !y) msg = T.dateErr.missing;
  else if (dt.getUTCDate() !== d || dt.getUTCMonth() !== m - 1) msg = T.dateErr.bad;
  else if (y < y0 || iso > today) msg = T.dateErr.range(I(String(y0)));
  err.hidden = !msg; err.textContent = msg; root.classList.toggle("bad", !!msg);
  return msg ? null : iso;
}

export function crumbs(items) {
  return `<nav class="crumbs" aria-label="${esc(S.T.crumbs)}"><ol>${items.map(([label, href], i) => { const l = String(label).length > 64 ? String(label).slice(0, 62).replace(/\s+\S*$/, "") + " …" : label;
    return `<li>${href && i < items.length - 1 ? `<a href="${esc(href)}">${esc(l)}</a>` : `<bdi${i === items.length - 1 ? ' aria-current="page"' : ""}>${esc(l)}</bdi>`}</li>`; }).join("")}</ol></nav>`;
}

export function pageHead(mainHTML, asideHTML = "", cls = "") {
  return `<section class="page-head ph2${cls ? " " + cls : ""}"><div class="wrap"><div class="ph-main">${mainHTML}</div>${asideHTML ? `<div class="ph-aside">${asideHTML}</div>` : ""}</div></section>`;
}

export function enNote() {
  return S.lang === "en" ? `<p class="en-note">${esc(S.T.enNote)}</p>` : "";
}

export function errorBox(el, retry, err) {
  const nf = err && err.status === 404;
  el.innerHTML = `<div class="wrap err-box"><p role="alert">${esc(F(errorText(err)))}</p><p class="row">${nf ? `<a class="btn quiet" href="#/">${esc(S.T.nf.home)}</a><a class="btn quiet" href="#/texts">${esc(S.T.nf.texts)}</a>` : `<button class="btn quiet" type="button" data-retry>${esc(S.T.retry)}</button>`}</p></div>`;
  const b = el.querySelector("[data-retry]"); if (b) b.onclick = retry;
}
export function placeholder(n = 4) {
  return `<div class="wrap" aria-busy="true"><span class="sr" role="status">${esc(S.T.loading)}</span>${Array.from({ length: n }, (_, i) => `<div class="ph" style="inline-size:${90 - i * 12}%"></div>`).join("")}</div>`;
}

export async function copyText(text, btn) {
  try { await navigator.clipboard.writeText(text); } catch {
    const ta = document.createElement("textarea"); ta.value = text; ta.setAttribute("readonly", ""); ta.style.position = "fixed"; ta.style.opacity = "0";
    document.body.append(ta); ta.select(); try { document.execCommand("copy"); } catch {} ta.remove();
  }
  if (btn) { const old = btn.textContent; btn.textContent = S.T.copied; setTimeout(() => { btn.textContent = old; }, 1500); }
}

export function vizT(st) {
  const y0 = st.totals.first_year, y1 = st.totals.last_year;
  const ar0 = st.coverage?.ar?.per_year?.[0]?.year;
  const dec = Math.floor(+y1 / 10) * 10;
  const pl = st.pages_by_year_left_out?.no_year, tl = st.texts_by_decade_left_out || {};
  const P = (s) => (pl ? s : ""), Tx = (s) => (tl.no_year || tl.other_types ? s : "");
  return {
    ar: { hero: { def: `صفحات الطبعتين الفرنسية والعربية من الجريدة الرسمية التي نملكها، من ${y0} إلى ${y1}.` },
      pages: { note: `في الأرشيف المتوفر لدينا، تبدأ الطبعة الفرنسية سنة ${y0} والطبعة العربية سنة ${ar0}.` + P(` لا يضم هذا الرسم صفحاتٍ لم تُقرأ سنتها، وعددها ${N(pl)}.`) },
      texts: { note: `عقد ${dec} لم ينته بعد (حتى ${y1}).` + Tx(` لا يضم هذا الرسم النصوص التي لم تُقرأ سنتها (وعددها ${N(tl.no_year || 0)}) ولا نصوص الأنواع الأخرى (وعددها ${N(tl.other_types || 0)}).`) },
      err: { yearDef: `الحالات المؤكدة من مقارنة تواريخ الطبعتين، حسب سنة صدور النص. المقارنة ممكنة منذ ${ar0} فقط، حين تبدأ الطبعة العربية.` } },
    fr: { hero: { def: `Les pages des éditions française et arabe du Journal officiel que nous détenons, de ${y0} à ${y1}.` },
      pages: { note: `Dans les archives dont nous disposons, l'édition française commence en ${y0} et l'édition arabe en ${ar0}.` + P(` ${N(pl)} pages dont l'année n'a pas été lue ne sont pas dans ce graphique.`) },
      texts: { note: `La décennie ${dec} n'est pas finie (jusqu'en ${y1}).` + Tx(` Ne sont pas comptés ici : ${N(tl.no_year || 0)} textes dont l'année n'a pas été lue et ${N(tl.other_types || 0)} textes d'autres types.`) },
      err: { yearDef: `Cas confirmés de la comparaison des dates des deux éditions, par année du texte. La comparaison n'est possible que depuis ${ar0}, début de l'édition arabe.` } },
    en: { hero: { def: `The pages of the French and Arabic editions of the Official Gazette we hold, from ${y0} to ${y1}.` },
      pages: { note: `In the archive we hold, the French edition starts in ${y0} and the Arabic edition in ${ar0}.` + P(` ${N(pl)} pages whose year was not read are not in this chart.`) },
      texts: { note: `The ${dec}s are not over (up to ${y1}).` + Tx(` Not counted here: ${N(tl.no_year || 0)} texts whose year was not read and ${N(tl.other_types || 0)} texts of other types.`) },
      err: { yearDef: `Confirmed cases from comparing the dates of the two editions, by year of the text. The comparison is only possible from ${ar0}, when the Arabic edition starts.` } },
  }[S.lang];
}

export function nextLinks(links, title) {
  return `<section class="band"><div class="wrap"><h2>${esc(title)}</h2><p class="next-links">${links.map(([l, h]) => `<a class="go" href="${esc(h)}">${esc(l)}</a>`).join("")}</p></div></section>`;
}
