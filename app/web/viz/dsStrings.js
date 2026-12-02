
const AR_TEXTS = ["نص واحد", "نصان", "نصوص", "نصا", "نص"];
const AR_ORD = ["أمر قانوني واحد", "أمران قانونيان", "أوامر قانونية", "أمرا قانونيا", "أمر قانوني"];
const AR_LAWS = ["قانون جديد واحد", "قانونان جديدان", "قوانين جديدة", "قانونا جديدا", "قانون جديد"];

const SECTORS = {
  "Fonction publique / travail": ["الوظيفة العمومية والعمل", "Civil service and labour"], "Intérieur / décentralisation": ["الداخلية واللامركزية", "Interior and decentralisation"],
  "Défense": ["الدفاع", "Defence"], "Présidence / Premier ministère / Gouvernement": ["الرئاسة والوزارة الأولى والحكومة", "Presidency, Prime Minister's office, Government"],
  "Économie / plan / commerce": ["الاقتصاد والتخطيط والتجارة", "Economy, planning and trade"], "Éducation / enseignement / recherche": ["التعليم والبحث", "Education and research"],
  "Justice": ["العدل", "Justice"], "Finances / budget": ["المالية والميزانية", "Finance and budget"], "Mines / pétrole / énergie / industrie": ["المعادن والنفط والطاقة والصناعة", "Mines, oil, energy and industry"],
  "Culture / communication / affaires islamiques": ["الثقافة والاتصال والشؤون الإسلامية", "Culture, communication and Islamic affairs"], "Santé / affaires sociales": ["الصحة والشؤون الاجتماعية", "Health and social affairs"],
  "Affaires étrangères": ["الشؤون الخارجية", "Foreign affairs"], "Équipement / transports": ["التجهيز والنقل", "Infrastructure and transport"], "Pêche / mer": ["الصيد والبحر", "Fisheries and the sea"],
  "Autre / non classé": ["أخرى / غير مصنّف", "Other / not classified"], "Hydraulique / eau": ["المياه", "Water"], "Agriculture / élevage / développement rural": ["الزراعة والتنمية الريفية", "Agriculture, livestock and rural development"],
  "Habitat / urbanisme / foncier": ["الإسكان والعمران والعقار", "Housing, urban planning and land"], "Jeunesse / sports": ["الشباب والرياضة", "Youth and sports"], "Environnement": ["البيئة", "Environment"],
  "Tourisme / artisanat": ["السياحة والصناعة التقليدية", "Tourism and crafts"], "Postes / télécommunications / numérique": ["البريد والاتصالات والرقمنة", "Post, telecoms and digital"], "Femme / famille / action sociale": ["المرأة والأسرة والعمل الاجتماعي", "Women, family and social action"],
};
export const UNCLASSIFIED_SECTOR = "Autre / non classé";
export const sectorName = (s, lang) => (lang === "fr" ? s : (SECTORS[s] || [s, s])[lang === "ar" ? 0 : 1]);

const SUBJECTS = {
  "Individual measure (appointment, career, honours)": ["Mesure individuelle (nomination, carrière, distinctions)", "تدبير فردي (تعيين، مسار مهني، أوسمة)"],
  "Recruitment, exams and training": ["Recrutement, examens, formation", "اكتتاب ومسابقات وتكوين"],
  "State organisation (bodies, attributions, public establishments)": ["Organisation de l'État (organes, attributions, établissements publics)", "تنظيم الدولة (هيئات، اختصاصات، مؤسسات عمومية)"],
  "Public finance and tax": ["Finances publiques et fiscalité", "المالية العامة والضرائب"],
  "International agreements": ["Accords internationaux", "اتفاقيات دولية"],
  "Land and state property": ["Foncier et domaine de l'État", "العقار وأملاك الدولة"],
  "Licences, permits and approvals": ["Licences, permis, agréments", "رخص وتراخيص واعتمادات"],
  "Associations and civil society": ["Associations et société civile", "الجمعيات والمجتمع المدني"],
  "Justice, criminal and general codes": ["Justice, droit pénal, codes", "العدالة والقانون الجنائي والمدونات"],
  "Prices, pay and allowances": ["Prix, salaires, indemnités", "أسعار ورواتب وعلاوات"],
  "Elections and political institutions": ["Élections et institutions politiques", "الانتخابات والمؤسسات السياسية"],
};
export const NO_RULE = "(no rule)";
export const subjectName = (s, lang) => (lang === "en" ? s : (SUBJECTS[s] || [s, s])[lang === "fr" ? 0 : 1]);

export const DS = {
  en: {
    table: "Show the numbers as a table", keys: "Use the arrow keys to move from one value to the next.", every: "The table below gives every value.",
    highest: (d) => `Highest: ${d.x}.`, of: "of", texts: "texts",
    types: { loi: "Laws", ordonnance: "Ordinances", "décret": "Decrees", "arrêté": "Orders", "décision": "Decisions", "délibération": "Deliberations", circulaire: "Circulars" },
    kinds: { refers: "Reference in an article", cites: "Reference in the recitals", amends: "Amends", completes: "Supplements", repeals: "Repeals the whole text", repeals_contrary: "Repeals conflicting provisions" },
    resolved: "Linked to the exact text", unresolved: "Cited text not identified for certain",
    connected: "Linked to at least one other text", isolated: "No link found",
    col: { kind: "Kind of link", total: "Total", decade: "Decade", text: "Text", title: "Title", citedBy: "Cited by (texts)", rank: "Influence rank",
      subject: "Subject", sector: "Sector", share: "Share", type: "Type", texts: "Texts", linksIn: "Links received", linksOut: "Links made", exact: "Share linked to the exact text",
      digitsFr: "Reliable numbers, French pages", digitsAr: "Reliable numbers, Arabic pages", dated: "Texts whose date was read", arts: "Texts split into articles",
      fr2ar: "French texts found in Arabic", ar2fr: "Arabic texts found in French" },
    overview: {
      title: (d, f) => `The law as a network: ${f.n(d.nodes)} texts and ${f.n(d.resolved)} proven links`,
      sub: "Each point is one legal text. Its French and Arabic editions count as one text when their dates agree. We keep a link between two texts only with the sentence and the page that prove it. When we cannot tell for certain which text is cited, the link stays open.",
      tNodes: "legal texts", tEdges: "links found from one text to another", tRes: (d, f) => `of these links lead to the exact text (${f.p(d.pct)})`,
      tConn: (d, f) => `texts linked to at least one other (${f.p(d.pct)})`, tComp: "texts in the largest group of linked texts",
      pTypes: "Texts by type", pEdges: "Links by kind",
      src: (d, f) => `Source: Sanad's index of the texts of the Gazette and of the links between them, counted on ${f.date(d.generated)}.`,
    },
    degree: {
      title: "A few texts are cited by many others",
      sub: (d, f) => `How many links each text receives from other texts, and how many it makes. Most texts receive none, and ${f.n(d.c100)} are cited by ${f.n(100)} texts or more. Each line up the scale is ten times the one below (${f.n(1)}, ${f.n(10)}, ${f.n(100)}, ${f.n(1000)}), so the few large values stay visible.`,
      pIn: "Texts by number of links received", pOut: "Texts by number of links made",
      xIn: "Links received; each group is twice as wide as the one before (1, 2 to 3, 4 to 7 …).", xOut: "Links made.",
      zero: (d, f) => `Not shown: ${f.texts(d.n)} with no link.`,
      src: (d, f) => `Source: the same index, links of every kind that lead to the exact text. The most-linked text receives ${f.n(d.maxIn)} links; no text makes more than ${f.n(d.maxOut)}.`,
    },
    decade: {
      title: (d, f) => `Only ${f.p(d.pct)} of texts are linked to another text`,
      sub: "Texts by decade of the Gazette issue that printed them, split by whether at least one proven link ties them to another text. The figure above each column is the share of linked texts.",
      src: "Source: the same index. The decade is that of the Gazette issue, not the date of the text.",
    },
    changes: {
      title: "Changes to the law, decade by decade",
      sub: "Proven links by which one text amends, supplements or repeals another, by decade of the text that makes the change. A text that changes several articles of the same text counts once.",
      src: "Source: the same index, change links that lead to the exact text.",
    },
    hubs: {
      title: "The most-cited texts",
      sub: "How many texts cite each text, each citation with its proof. The table also gives the influence rank (PageRank: a citation from a much-cited text counts for more).",
      cited: (d, f) => `cited by ${f.texts(d.n)}`, rank: (d, f) => (d.r ? `influence rank ${f.n(d.r)}` : `influence rank beyond ${f.n(d.max)}`),
      src: "Source: the same index; the influence rank is computed on references only.",
    },
    sectors: {
      title: "The sector that probably issued each text",
      sub: "We assign it with rules, from the last ministry heading printed above the text. Grey: no heading was recognised.",
      hand: (d, f) => `Checked by hand on a sample only: the issuer was right for ${f.n(d.right)} of ${f.n(d.of)} texts.`,
      src: "Source: the headings printed above each text.",
    },
    proposal: {
      title: "Proposal: a subject for every text, from its title",
      sub: (d, f) => `${f.n(d.rules)} keyword rules, in French and Arabic, give each text a subject: the first rule that matches decides. This is not in the app yet. Grey: no rule matched.`,
      hand: (d, f) => `Checked by hand on a sample only: of ${f.n(d.n)} titles picked at random, ${f.n(d.ok)} of the ${f.n(d.lab)} labels given were right, and ${f.n(d.none)} titles got no label, ${f.n(d.ind)} of them individual measures. With so few titles, the true share of right labels is probably between ${f.p(d.lo)} and ${f.p(d.hi)}.`,
      none: "No rule matched",
      src: "Source: the titles of all texts in our index, sorted by the keyword rules.",
    },
    quality: {
      title: "Data quality by decade",
      sub: "Shares by decade of the Gazette issue. A low share shows where numbers must be checked on the page image, or where links are missing.",
      pDigits: "Pages whose numbers can be trusted", pActs: "Texts with a date and with articles", pTwins: "Texts also found in the other edition",
      fr: "French edition", ar: "Arabic edition", dated: "date read", arts: "articles found", fr2ar: "French texts found in Arabic", ar2fr: "Arabic texts found in French",
      src: (d, f) => `Source: the page index and the index of texts. In our archive the Arabic edition starts in ${d.arStart}, so its point for the ${f.decL(d.arDec)} covers that year only.`,
    },
    lawOrd: {
      title: (d, f) => (d.law80n === 0 ? `The 1980s: ${f.n(d.ord80)} ordinances and no new law` : `The 1980s: ${f.n(d.ord80)} ordinances and ${f.n(d.law80n)} new laws`),
      sub: (d, f) => `Laws and ordinances by decade of the Gazette issue. ${d.law80n === 0 ? "No law carries a number from the 1980s; " : ""}${f.n(d.ordCM)} ordinance titles (all decades) name a military committee as the body that issued them. The ${f.n(d.law80)} laws found in issues of the 1980s are older laws printed again.`,
      src: "Source: our index of texts, by decade of the Gazette issue.",
    },
  },

  fr: {
    table: "Afficher les chiffres en tableau", keys: "Les flèches du clavier passent d'une valeur à l'autre.", every: "Le tableau ci-dessous donne toutes les valeurs.",
    highest: (d) => `Valeur la plus haute : ${d.x}.`, of: "du", texts: "textes",
    types: { loi: "Lois", ordonnance: "Ordonnances", "décret": "Décrets", "arrêté": "Arrêtés", "décision": "Décisions", "délibération": "Délibérations", circulaire: "Circulaires" },
    kinds: { refers: "Renvoi dans un article", cites: "Référence dans les visas", amends: "Modifie", completes: "Complète", repeals: "Abroge tout le texte", repeals_contrary: "Abroge les dispositions contraires" },
    resolved: "Relié au texte exact", unresolved: "Texte visé non identifié avec certitude",
    connected: "Relié à au moins un autre texte", isolated: "Aucun lien trouvé",
    col: { kind: "Nature du lien", total: "Total", decade: "Décennie", text: "Texte", title: "Titre", citedBy: "Cité par (textes)", rank: "Rang d'influence",
      subject: "Sujet", sector: "Secteur", share: "Part", type: "Type", texts: "Textes", linksIn: "Liens reçus", linksOut: "Liens émis", exact: "Part reliée au texte exact",
      digitsFr: "Chiffres fiables, pages françaises", digitsAr: "Chiffres fiables, pages arabes", dated: "Textes dont la date a été lue", arts: "Textes découpés en articles",
      fr2ar: "Textes français retrouvés en arabe", ar2fr: "Textes arabes retrouvés en français" },
    overview: {
      title: (d, f) => `Le droit en réseau : ${f.n(d.nodes)} textes et ${f.n(d.resolved)} liens prouvés`,
      sub: "Chaque point est un texte juridique. Ses éditions française et arabe comptent pour un seul texte quand leurs dates concordent. Nous ne gardons un lien entre deux textes qu'avec la phrase et la page qui le prouvent. Quand nous ne pouvons pas identifier avec certitude le texte visé, le lien reste ouvert.",
      tNodes: "textes juridiques", tEdges: "liens trouvés d'un texte à un autre", tRes: (d, f) => `de ces liens mènent au texte exact (${f.p(d.pct)})`,
      tConn: (d, f) => `textes reliés à au moins un autre (${f.p(d.pct)})`, tComp: "textes dans le plus grand groupe de textes reliés entre eux",
      pTypes: "Textes par type", pEdges: "Liens par nature",
      src: (d, f) => `Source : l'index de Sanad des textes du Journal officiel et des liens entre eux, compté le ${f.date(d.generated)}.`,
    },
    degree: {
      title: "Quelques textes sont cités par beaucoup d'autres",
      sub: (d, f) => `Combien de liens chaque texte reçoit des autres textes, et combien il en émet. La plupart des textes n'en reçoivent aucun, et ${f.n(d.c100)} sont cités par ${f.n(100)} textes ou plus. Chaque ligne de l'échelle verticale vaut dix fois la précédente (${f.n(1)}, ${f.n(10)}, ${f.n(100)}, ${f.n(1000)}), pour que les rares grandes valeurs restent visibles.`,
      pIn: "Textes selon le nombre de liens reçus", pOut: "Textes selon le nombre de liens émis",
      xIn: "Liens reçus ; chaque groupe est deux fois plus large que le précédent (1, 2 à 3, 4 à 7 …).", xOut: "Liens émis.",
      zero: (d, f) => `Non représentés : ${f.texts(d.n)} sans aucun lien.`,
      src: (d, f) => `Source : le même index, liens de toute nature qui mènent au texte exact. Le texte le plus relié reçoit ${f.n(d.maxIn)} liens ; aucun texte n'en émet plus de ${f.n(d.maxOut)}.`,
    },
    decade: {
      title: (d, f) => `Seuls ${f.p(d.pct)} des textes sont reliés à un autre texte`,
      sub: "Textes par décennie du numéro du Journal officiel qui les publie, selon qu'au moins un lien prouvé les relie ou non à un autre texte. Le chiffre au-dessus de chaque colonne est la part de textes reliés.",
      src: "Source : le même index. La décennie est celle du numéro du Journal officiel, pas la date du texte.",
    },
    changes: {
      title: "Les modifications du droit, décennie par décennie",
      sub: "Liens prouvés par lesquels un texte en modifie, en complète ou en abroge un autre, par décennie du texte qui fait la modification. Un texte qui change plusieurs articles du même texte compte une fois.",
      src: "Source : le même index, liens de modification qui mènent au texte exact.",
    },
    hubs: {
      title: "Les textes les plus cités",
      sub: "Combien de textes citent chaque texte, chaque citation avec sa preuve. Le tableau donne aussi le rang d'influence (PageRank : une citation venant d'un texte très cité compte davantage).",
      cited: (d, f) => `cité par ${f.texts(d.n)}`, rank: (d, f) => (d.r ? `rang d'influence : ${f.n(d.r)}` : `rang d'influence : au-delà de ${f.n(d.max)}`),
      src: "Source : le même index ; le rang d'influence est calculé sur les seules références.",
    },
    sectors: {
      title: "Le secteur qui a probablement émis chaque texte",
      sub: "Nous l'attribuons par des règles, d'après le dernier en-tête de ministère imprimé au-dessus du texte. En gris : aucun en-tête reconnu.",
      hand: (d, f) => `Contrôle à la main sur un échantillon seulement : l'émetteur était juste pour ${f.n(d.right)} textes sur ${f.n(d.of)}.`,
      src: "Source : les en-têtes imprimés au-dessus de chaque texte.",
    },
    proposal: {
      title: "Proposition : un sujet pour chaque texte, d'après son titre",
      sub: (d, f) => `${f.n(d.rules)} règles de mots-clés, en français et en arabe, donnent un sujet à chaque texte : la première règle qui s'applique décide. Ce n'est pas encore dans l'application. En gris : aucune règle ne s'applique.`,
      hand: (d, f) => `Contrôle à la main sur un échantillon seulement : sur ${f.n(d.n)} titres tirés au hasard, ${f.n(d.ok)} des ${f.n(d.lab)} étiquettes données étaient justes, et ${f.n(d.none)} titres n'ont reçu aucune étiquette, dont ${f.n(d.ind)} mesures individuelles. Avec si peu de titres, la vraie part d'étiquettes justes se situe probablement entre ${f.p(d.lo)} et ${f.p(d.hi)}.`,
      none: "Aucune règle ne s'applique",
      src: "Source : les titres de tous les textes de l'index, triés par les règles de mots-clés.",
    },
    quality: {
      title: "Qualité des données par décennie",
      sub: "Parts par décennie du numéro du Journal officiel. Une part basse montre où vérifier les chiffres sur l'image de la page, ou bien où des liens manquent.",
      pDigits: "Pages aux chiffres fiables", pActs: "Textes datés et découpés en articles", pTwins: "Textes retrouvés aussi dans l'autre édition",
      fr: "Édition française", ar: "Édition arabe", dated: "date lue", arts: "articles trouvés", fr2ar: "Textes français retrouvés en arabe", ar2fr: "Textes arabes retrouvés en français",
      src: (d, f) => `Source : l'index des pages et l'index des textes. Dans nos archives, l'édition arabe commence en ${d.arStart} : son point de la décennie ${f.decL(d.arDec)} ne couvre que cette année.`,
    },
    lawOrd: {
      title: (d, f) => (d.law80n === 0 ? `Années 1980 : ${f.n(d.ord80)} ordonnances et aucune loi nouvelle` : `Années 1980 : ${f.n(d.ord80)} ordonnances et ${f.n(d.law80n)} lois nouvelles`),
      sub: (d, f) => `Lois et ordonnances par décennie du numéro du Journal officiel. ${d.law80n === 0 ? "Aucune loi ne porte un numéro des années 1980 ; " : ""}${f.n(d.ordCM)} titres d'ordonnance (toutes décennies) nomment un comité militaire comme auteur. Les ${f.n(d.law80)} lois trouvées dans des numéros des années 1980 sont des lois plus anciennes réimprimées.`,
      src: "Source : l'index des textes, par décennie du numéro du Journal officiel.",
    },
  },

  ar: {
    table: "عرض الأرقام في جدول", keys: "استعمل أسهم لوحة المفاتيح للانتقال من قيمة إلى أخرى.", every: "في الجدول أدناه كل القيم.",
    highest: (d) => `القيمة الأعلى: ${d.x}.`, of: "بتاريخ", texts: "نصوص",
    types: { loi: "قوانين", ordonnance: "أوامر قانونية", "décret": "مراسيم", "arrêté": "مقررات", "décision": "قرارات", "délibération": "مداولات", circulaire: "تعميمات" },
    kinds: { refers: "إحالة داخل مادة", cites: "إحالة في التأشيرات", amends: "يعدّل", completes: "يكمّل", repeals: "يلغي النص كله", repeals_contrary: "يلغي الأحكام المخالفة" },
    resolved: "مرتبط بالنص المقصود بدقة", unresolved: "النص المقصود غير محدد بيقين",
    connected: "مرتبط بنص آخر على الأقل", isolated: "بلا رابط",
    col: { kind: "نوع الرابط", total: "المجموع", decade: "العقد", text: "النص", title: "العنوان", citedBy: "عدد النصوص المحيلة إليه", rank: "ترتيب التأثير",
      subject: "الموضوع", sector: "القطاع", share: "النسبة", type: "النوع", texts: "عدد النصوص", linksIn: "الروابط الواردة", linksOut: "الروابط الصادرة", exact: "نسبة المرتبط بالنص المقصود بدقة",
      digitsFr: "أرقام موثوقة، الصفحات الفرنسية", digitsAr: "أرقام موثوقة، الصفحات العربية", dated: "نصوص قُرئ تاريخها", arts: "نصوص مقسمة إلى مواد",
      fr2ar: "نصوص فرنسية موجودة بالعربية", ar2fr: "نصوص عربية موجودة بالفرنسية" },
    overview: {
      title: (d, f) => `القانون كشبكة: ${f.ar(d.nodes, AR_TEXTS)} و${f.n(d.resolved)} من الروابط المثبتة`,
      sub: "كل نقطة نص قانوني واحد، وتُعدّ طبعتاه الفرنسية والعربية نصًا واحدًا حين يتطابق تاريخاهما. ولا نحفظ رابطًا بين نصين إلا مع الجملة والصفحة اللتين تثبتانه. وحين لا نستطيع أن نحدد بيقين النص المقصود، نترك الرابط مفتوحًا.",
      tNodes: "النصوص القانونية", tEdges: "الروابط الموجودة من نص إلى آخر", tRes: (d, f) => `منها تصل إلى النص المقصود بدقة (${f.p(d.pct)})`,
      tConn: (d, f) => `نصوص مرتبطة بنص آخر على الأقل (${f.p(d.pct)})`, tComp: "نصوص في أكبر مجموعة من النصوص المترابطة",
      pTypes: "النصوص حسب النوع", pEdges: "الروابط حسب النوع",
      src: (d, f) => `المصدر: فهرس سند لنصوص الجريدة الرسمية والروابط بينها، بتاريخ ${f.date(d.generated)}.`,
    },
    degree: {
      title: "نصوص قليلة تحيل إليها نصوص كثيرة",
      sub: (d, f) => `عدد الروابط التي يتلقاها كل نص من النصوص الأخرى، وعدد الروابط التي يُصدرها. معظم النصوص لا يتلقى أي رابط، وعدد النصوص التي يحيل إليها ${f.n(100)} نص أو أكثر: ${f.n(d.c100)}. وكل خط في السلّم العمودي يساوي عشرة أضعاف الخط الذي تحته (${f.n(1)}، ${f.n(10)}، ${f.n(100)}، ${f.n(1000)})، لتبقى القيم الكبيرة النادرة ظاهرة.`,
      pIn: "النصوص حسب عدد الروابط الواردة", pOut: "النصوص حسب عدد الروابط الصادرة",
      xIn: (d, f) => `الروابط الواردة؛ كل فئة ضعف عرض الفئة التي قبلها (${f.iso("1")}، من ${f.iso("2")} إلى ${f.iso("3")}، من ${f.iso("4")} إلى ${f.iso("7")} …).`, xOut: "الروابط الصادرة.",
      zero: (d, f) => `لا تظهر في الرسم: ${f.ar(d.n, AR_TEXTS)} بلا أي رابط.`,
      src: (d, f) => `المصدر: الفهرس نفسه، كل أنواع الروابط التي تصل إلى النص المقصود بدقة. أكبر عدد من الروابط الواردة إلى نص واحد: ${f.n(d.maxIn)}، وأكبر عدد من الروابط الصادرة من نص واحد: ${f.n(d.maxOut)}.`,
    },
    decade: {
      title: (d, f) => `نسبة النصوص المرتبطة بنص آخر لا تتجاوز ${f.p(d.pct)}`,
      sub: "النصوص حسب عقد عدد الجريدة الذي نشرها، مقسومة إلى نصوص يربطها رابط مثبت واحد على الأقل بنص آخر، ونصوص بلا رابط. والرقم فوق كل عمود هو نسبة النصوص المرتبطة.",
      src: "المصدر: الفهرس نفسه. العقد هو عقد عدد الجريدة، لا تاريخ النص.",
    },
    changes: {
      title: "تعديلات القانون عقدًا بعد عقد",
      sub: "الروابط المثبتة التي يعدّل بها نص نصًا آخر أو يكمّله أو يلغيه، حسب عقد النص الذي أجرى التغيير. والنص الذي يغيّر عدة مواد من النص نفسه يُحسب مرة واحدة.",
      src: "المصدر: الفهرس نفسه، روابط التغيير التي تصل إلى النص المقصود بدقة.",
    },
    hubs: {
      title: "النصوص الأكثر إحالة إليها",
      sub: "عدد النصوص التي تحيل إلى كل نص، ولكل إحالة دليلها. ويعطي الجدول أيضًا ترتيب التأثير (PageRank: الإحالة الآتية من نص تحيل إليه نصوص كثيرة تزن أكثر).",
      cited: (d, f) => `عدد النصوص المحيلة إليه: ${f.n(d.n)}`, rank: (d, f) => (d.r ? `ترتيب التأثير: ${f.n(d.r)}` : `ترتيب التأثير: بعد ${f.n(d.max)}`),
      src: "المصدر: الفهرس نفسه، ويُحسب ترتيب التأثير على الإحالات وحدها.",
    },
    sectors: {
      title: "القطاع الذي أصدر كل نص على الأرجح",
      sub: "نحدّده بقواعد، انطلاقًا من آخر عنوان وزارة مطبوع فوق النص. الرمادي: لم نتعرّف على أي عنوان.",
      hand: (d, f) => `فحص يدوي لعينة فقط: كان المُصدِر صحيحًا في ${f.n(d.right)} من أصل ${f.n(d.of)}.`,
      src: "المصدر: العناوين المطبوعة فوق كل نص.",
    },
    proposal: {
      title: "مقترح: موضوع لكل نص انطلاقًا من عنوانه",
      sub: (d, f) => `تعطي قواعد الكلمات المفتاحية، بالفرنسية والعربية، موضوعًا لكل نص، وعددها ${f.n(d.rules)}. وأول قاعدة تنطبق على العنوان هي التي تحدد الموضوع. لم يُضَف هذا إلى التطبيق بعد. الرمادي: لم تنطبق أي قاعدة.`,
      hand: (d, f) => `فحص يدوي لعينة فقط: اخترنا عشوائيًا عناوين عددها ${f.n(d.n)}، فكانت التصنيفات المعطاة صحيحة في ${f.n(d.ok)} من أصل ${f.n(d.lab)}، وبقيت عناوين عددها ${f.n(d.none)} بلا تصنيف، منها ${f.n(d.ind)} من التدابير الفردية. ولأن العينة صغيرة، فالنسبة الحقيقية للتصنيفات الصحيحة تقع على الأرجح بين ${f.p(d.lo)} و${f.p(d.hi)}.`,
      none: "لم تنطبق أي قاعدة",
      src: "المصدر: عناوين كل النصوص في فهرسنا، مصنفة بقواعد الكلمات المفتاحية.",
    },
    quality: {
      title: "جودة البيانات حسب العقد",
      sub: "النسب حسب عقد عدد الجريدة. وتدل النسبة المنخفضة على المواضع التي يجب فيها التحقق من الأرقام على صورة الصفحة، أو التي تنقص فيها روابط.",
      pDigits: "صفحات أرقامها موثوقة", pActs: "نصوص مؤرخة ومقسمة إلى مواد", pTwins: "نصوص موجودة في الطبعة الأخرى أيضًا",
      fr: "الطبعة الفرنسية", ar: "الطبعة العربية", dated: "التاريخ مقروء", arts: "وُجدت المواد", fr2ar: "نصوص فرنسية موجودة بالعربية", ar2fr: "نصوص عربية موجودة بالفرنسية",
      src: (d, f) => `المصدر: فهرس الصفحات وفهرس النصوص. تبدأ الطبعة العربية في أرشيفنا سنة ${f.iso(d.arStart)}، فنقطتها في عقد ${f.decL(d.arDec)} تخص تلك السنة وحدها.`,
    },
    lawOrd: {
      title: (d, f) => (d.law80n === 0 ? `الثمانينيات: ${f.ar(d.ord80, AR_ORD)} ولا قانون جديد` : `الثمانينيات: ${f.ar(d.ord80, AR_ORD)} و${f.ar(d.law80n, AR_LAWS)}`),
      sub: (d, f) => `القوانين والأوامر القانونية حسب عقد عدد الجريدة. ${d.law80n === 0 ? "لا يحمل أي قانون رقمًا من الثمانينيات. " : ""}وعدد عناوين الأوامر القانونية (في كل العقود) التي تذكر لجنة عسكرية جهةً أصدرتها: ${f.n(d.ordCM)}. أما القوانين الموجودة في أعداد الثمانينيات، وعددها ${f.n(d.law80)}، فهي قوانين أقدم أعيد نشرها.`,
      src: "المصدر: فهرس نصوصنا، حسب عقد عدد الجريدة.",
    },
  },
};

export const AR_TEXT_FORMS = AR_TEXTS;
