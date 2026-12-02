const num = (n) => Number(String(n).replace(/[^\d]/g, ""));
const ar = (n, [one, two, few, many, hundred]) => {
  const v = num(n), r = v % 100;
  if (v === 1) return one;
  if (v === 2) return two;
  if (r >= 3 && r <= 10) return `${n} ${few}`;
  if (v > 2 && r <= 2) return `${n} ${hundred}`;
  return `${n} ${many}`;
};
const fr = (n, one, many) => `${n} ${num(n) <= 1 ? one : many}`;
const en = (n, one, many) => `${n} ${num(n) === 1 ? one : many}`;

const AR_TEXT = ["نص واحد", "نصّان", "نصوص", "نصًّا", "نص"];
const AR_LINK = ["رابط واحد", "رابطان", "روابط", "رابطًا", "رابط"];
const AR_REF = ["إحالة واحدة", "إحالتان", "إحالات", "إحالةً", "إحالة"];
const AR_CHG = ["تعديل أو إكمال واحد", "تعديلان أو إكمالان", "تعديلات أو إكمالات", "تعديلًا أو إكمالًا", "تعديل أو إكمال"];
const AR_REP = ["إلغاء واحد", "إلغاءان", "إلغاءات", "إلغاءً", "إلغاء"];

export const NETFULL = {
  ar: {
    title: "كل نصوص الجريدة الرسمية",
    def: "كل نقطة نص. في الوسط النصوص المرتبطة بغيرها، وفي الحلقة الخارجية النصوص التي لم نجد لها أي رابط، مرتبة حسب السنة.",
    viewLabel: "خريطة النصوص",
    loadFailed: "تعذّر تحميل الخريطة. أعد تحميل الصفحة.",
    summary: (texts, linked, isolated, links, ref, chg, rep) =>
      `في الخريطة ${ar(texts, AR_TEXT)}. ${ar(linked, AR_TEXT)} منها مرتبطة بنص آخر على الأقل، و${ar(isolated, AR_TEXT)} لم نجد لها أي رابط. ` +
      `وبين النصوص ${ar(links, AR_LINK)}: ${ar(ref, AR_REF)}، و${ar(chg, AR_CHG)}، و${ar(rep, AR_REP)}.`,
    zoomIn: "تكبير", zoomOut: "تصغير", reset: "عرض الكل", full: "ملء الشاشة", exitFull: "إغلاق ملء الشاشة", controls: "أدوات الخريطة",
    hint: "اسحب أو استعمل الأسهم للتحريك. للتكبير: + و− أو Ctrl مع العجلة. اضغط على نقطة لفتح النص.",
    hintTouch: "حرّك الخريطة وكبّرها بإصبعين، أو افتحها في ملء الشاشة. المس نقطة لترى النص.",
    hintFullTouch: "حرّك الخريطة بإصبع واحدة وكبّرها بإصبعين. المس نقطة لترى النص.",
    search: "ابحث عن نص في الخريطة", searchPh: "رقم النص أو كلمات من عنوانه", searchEx: "مثلًا: 2004-017 أو: الصيد",
    clear: "مسح البحث", show: "أظهر في الخريطة", showShort: "أظهر",
    matches: (n) => ar(n, ["نص واحد يطابق البحث", "نصّان يطابقان البحث", "نصوص تطابق البحث", "نصًّا تطابق البحث", "نص تطابق البحث"]),
    firstMatches: "النتائج الأولى، الأكثر روابط أولًا:",
    noMatch: "لا يطابق البحث أي نص.",
    loadingTitles: "جارٍ تحميل العناوين…",
    titlesFailed: "تعذّر تحميل العناوين. البحث بالرقم ما زال ممكنًا.",
    legendTypes: "نوع النص", legendHint: "اضغط على نوع لإخفائه أو إظهاره.",
    classes: { law: "قوانين وأوامر قانونية", decree: "مراسيم", order: "مقررات", decision: "قرارات", other: "نصوص أخرى" },
    legendLinks: "الروابط", linksHint: "خط بين نصين: الأول يعدّل الثاني أو يلغيه أو يحيل إليه.",
    edgeClasses: { change: "تعديل أو إكمال", repeal: "إلغاء", reference: "إحالة" },
    sizeNote: "كلما كثرت روابط النص كبرت نقطته.",
    ringNote: (y0, y1) => `الحلقة الخارجية: النصوص التي لم نجد لها أي رابط، حسب سنتها، من ${y0} في الأعلى مع اتجاه عقارب الساعة حتى ${y1}. كلما كثرت نصوص السنة زاد سمك شريطها.`,
    noYear: "سنة غير مقروءة",
    links: (n, ref, chg, rep) => `${ar(n, AR_LINK)}: ` + [num(ref) && ar(ref, AR_REF), num(chg) && ar(chg, AR_CHG), num(rep) && ar(rep, AR_REP)].filter(Boolean).join("، "),
    noLinks: "لم نجد له أي رابط",
    year: (y) => `سنة ${y}`,
    open: "افتح النص", clickOpen: "اضغط على النقطة لفتح النص", tapAgain: "المس النقطة مرة ثانية لفتح النص",
    tableTitle: (n) => `النصوص الـ${n} الأكثر روابط`,
    tableHead: ["النص", "النوع", "السنة", "الروابط"],
  },

  fr: {
    title: "Tous les textes du Journal officiel",
    def: "Chaque point est un texte. Au centre, les textes reliés à d’autres. Dans l’anneau extérieur, ceux pour lesquels nous n’avons trouvé aucun lien, rangés par année.",
    viewLabel: "Carte des textes",
    loadFailed: "La carte n’a pas pu être chargée. Rechargez la page.",
    summary: (texts, linked, isolated, links, ref, chg, rep) =>
      `${fr(texts, "texte", "textes")} sur la carte. ${linked} sont reliés à au moins un autre texte ; pour ${isolated}, nous n’avons trouvé aucun lien. ` +
      `${fr(links, "lien", "liens")} entre eux : ${fr(ref, "renvoi", "renvois")}, ${fr(chg, "modification ou complément", "modifications ou compléments")} et ${fr(rep, "abrogation", "abrogations")}.`,
    zoomIn: "Zoom avant", zoomOut: "Zoom arrière", reset: "Tout afficher", full: "Plein écran", exitFull: "Quitter le plein écran", controls: "Commandes de la carte",
    hint: "Faites glisser ou utilisez les flèches pour déplacer. Zoom : + et − ou Ctrl et la molette. Cliquez sur un point pour ouvrir le texte.",
    hintTouch: "Déplacez et zoomez avec deux doigts, ou passez en plein écran. Touchez un point pour voir le texte.",
    hintFullTouch: "Déplacez la carte avec un doigt, zoomez avec deux. Touchez un point pour voir le texte.",
    search: "Trouver un texte sur la carte", searchPh: "Numéro ou mots du titre", searchEx: "Par exemple : 2004-017 ou : pêche",
    clear: "Effacer la recherche", show: "Voir sur la carte", showShort: "Voir",
    matches: (n) => (num(n) <= 1 ? `${n} texte correspond` : `${n} textes correspondent`),
    firstMatches: "Les premiers résultats, les plus reliés d’abord :",
    noMatch: "Aucun texte ne correspond.",
    loadingTitles: "Chargement des titres…",
    titlesFailed: "Les titres n’ont pas pu être chargés. La recherche par numéro reste possible.",
    legendTypes: "Type de texte", legendHint: "Cliquez sur un type pour le masquer ou l’afficher.",
    classes: { law: "Lois et ordonnances", decree: "Décrets", order: "Arrêtés", decision: "Décisions", other: "Autres textes" },
    legendLinks: "Liens", linksHint: "Un trait relie deux textes : le premier modifie le second, l’abroge ou y renvoie.",
    edgeClasses: { change: "Modification ou complément", repeal: "Abrogation", reference: "Renvoi" },
    sizeNote: "Plus un texte a de liens, plus son point est gros.",
    ringNote: (y0, y1) => `Anneau extérieur : les textes sans lien trouvé, par année, de ${y0} en haut jusqu’à ${y1}, dans le sens des aiguilles d’une montre. Plus une année compte de textes, plus sa bande est épaisse.`,
    noYear: "Année non lue",
    links: (n, ref, chg, rep) => `${fr(n, "lien", "liens")} : ` + [num(ref) && fr(ref, "renvoi", "renvois"), num(chg) && fr(chg, "modification ou complément", "modifications ou compléments"), num(rep) && fr(rep, "abrogation", "abrogations")].filter(Boolean).join(", "),
    noLinks: "Aucun lien trouvé",
    year: (y) => `Année ${y}`,
    open: "Ouvrir le texte", clickOpen: "Cliquez sur le point pour ouvrir le texte", tapAgain: "Touchez encore le point pour ouvrir le texte",
    tableTitle: (n) => `Les ${n} textes qui ont le plus de liens`,
    tableHead: ["Texte", "Type", "Année", "Liens"],
  },

  en: {
    title: "Every text in the Official Gazette",
    def: "Each dot is a text. Texts linked to others sit in the centre. Texts with no link found sit in the outer ring, by year.",
    viewLabel: "Map of the texts",
    loadFailed: "The map could not be loaded. Reload the page.",
    summary: (texts, linked, isolated, links, ref, chg, rep) =>
      `${en(texts, "text", "texts")} on the map. ${linked} are linked to at least one other text; for ${isolated} we found no link. ` +
      `${en(links, "link", "links")} between them: ${en(ref, "reference", "references")}, ${en(chg, "amendment or supplement", "amendments or supplements")} and ${en(rep, "repeal", "repeals")}.`,
    zoomIn: "Zoom in", zoomOut: "Zoom out", reset: "Show everything", full: "Full screen", exitFull: "Close full screen", controls: "Map controls",
    hint: "Drag or use the arrow keys to move. Zoom with + and − or Ctrl and the wheel. Click a dot to open the text.",
    hintTouch: "Move and zoom with two fingers, or open full screen. Tap a dot to see the text.",
    hintFullTouch: "Move the map with one finger, zoom with two. Tap a dot to see the text.",
    search: "Find a text on the map", searchPh: "Number or words of the title", searchEx: "For example: 2004-017 or: fishing",
    clear: "Clear the search", show: "Show on the map", showShort: "Show",
    matches: (n) => (num(n) === 1 ? `${n} text matches` : `${n} texts match`),
    firstMatches: "First results, most linked first:",
    noMatch: "No text matches.",
    loadingTitles: "Loading the titles…",
    titlesFailed: "The titles could not be loaded. You can still search by number.",
    legendTypes: "Type of text", legendHint: "Click a type to hide or show it.",
    classes: { law: "Laws and ordinances", decree: "Decrees", order: "Orders", decision: "Decisions", other: "Other texts" },
    legendLinks: "Links", linksHint: "A line joins two texts: the first amends the second, repeals it or refers to it.",
    edgeClasses: { change: "Amendment or supplement", repeal: "Repeal", reference: "Reference" },
    sizeNote: "The more links a text has, the bigger its dot.",
    ringNote: (y0, y1) => `Outer ring: texts with no link found, by year, from ${y0} at the top, clockwise to ${y1}. The more texts a year has, the thicker its band.`,
    noYear: "Year not read",
    links: (n, ref, chg, rep) => `${en(n, "link", "links")}: ` + [num(ref) && en(ref, "reference", "references"), num(chg) && en(chg, "amendment or supplement", "amendments or supplements"), num(rep) && en(rep, "repeal", "repeals")].filter(Boolean).join(", "),
    noLinks: "No link found",
    year: (y) => `Year ${y}`,
    open: "Open the text", clickOpen: "Click the dot to open the text", tapAgain: "Tap the dot again to open the text",
    tableTitle: (n) => `The ${n} texts with the most links`,
    tableHead: ["Text", "Type", "Year", "Links"],
  },
};
