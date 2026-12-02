
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

export function fmtNum(n, lang) {
  return new Intl.NumberFormat(lang === "en" ? "en-GB" : "fr-FR").format(n);
}

const MONTHS = {
  ar: ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"],
  fr: ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"],
  en: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
};
export function fmtDate(iso, lang) {
  if (!iso) return "";
  const [y, m, d] = String(iso).split("-").map(Number);
  if (!m) return String(y);
  return `${d === 1 && lang === "fr" ? "1er" : d} ${MONTHS[lang][m - 1]} ${y}`;
}

export const ltr = (s) => `⁦${s}⁩`;

export function actNo(number, year) {
  let n = String(number ?? "").trim();
  const y = String(year ?? "").trim();
  if (!/^\d{4}$/.test(y) || !/^\d+$/.test(n)) return y ? `${n}-${y}` : n;
  const yy = y.slice(2);
  if (+y < 2000 && n.length > 3 && n.startsWith(yy)) n = n.slice(2);
  if (+y >= 2000 && n.length > 4 && n.startsWith(y)) n = n.slice(4);
  n = n.padStart(3, "0");
  return +y >= 2000 ? `${y}\u2060-\u2060${n}` : `${yy}\u2060-\u2060${n}`;
}

const TYPES = {
  ar: { loi: "القانون", ordonnance: "الأمر القانوني", "décret": "المرسوم", "arrêté": "المقرر", "décision": "القرار", circulaire: "التعميم", "délibération": "المداولة" },
  fr: { loi: "Loi", ordonnance: "Ordonnance", "décret": "Décret", "arrêté": "Arrêté", "décision": "Décision", circulaire: "Circulaire", "délibération": "Délibération" },
  en: { loi: "Law", ordonnance: "Ordinance", "décret": "Decree", "arrêté": "Order", "décision": "Decision", circulaire: "Circular", "délibération": "Deliberation" },
};
export const typeName = (type, lang) => TYPES[lang][type] || type;

export function actName(type, number, year, lang) {
  const no = ltr(actNo(number, year));
  if (lang === "ar") return `${typeName(type, "ar")} رقم ${no}`;
  if (lang === "fr") return `${typeName(type, "fr")} n° ${no}`;
  return `${typeName(type, "en")} no. ${no}`;
}

export function frFix(s) {
  return String(s ?? "")
    .replace(/[  ]([?;:!»])/g, " $1")
    .replace(/«[  ]/g, "« ")
    .replace(/\b(n°|no\.) /g, "$1 ");
}

export const issueOf = (file) => { const m = /jo-+(\d{4})-([\d-]+?)(?:-(?:bis|sp|sup|fr))?(?:-ar(?:-[a-z0-9]+)?)?\.pdf$/.exec(file || ""); return m ? m[2] : ""; };
export const edLang = (file) => (file && /-ar(?:-[a-z0-9]+)?\.pdf$/.test(file) ? "ar" : "fr");
export const isGazette = (file) => /^mauritanie-jo/.test(file || "");

export const isAr = (s) => { const a = (String(s || "").match(/[؀-ۿ]/g) || []).length; return a > 0 && a > (String(s || "").match(/[A-Za-zÀ-ÿ]/g) || []).length; };
export const textLang = (s) => (isAr(s) ? "ar" : "fr");
export const lawAttrs = (s) => { const l = textLang(s); return `lang="${l}" dir="${l === "ar" ? "rtl" : "ltr"}" class="law law-${l}"`; };

export const fold = (s) => String(s || "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
