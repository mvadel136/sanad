"""Index of every act published in the Journal officiel (1959-2026), French and Arabic, from the act HEADINGS. No AWS call, no LLM.
A heading = a line that starts with an act type + number + date ("Décret n° 2019-037 du 12 mars 2019 …", "مرسوم رقم 029 – 2011 صادر بتاريخ …").
Lines starting with "Vu", or citations in the middle of a sentence, are not headings.
Per act: type, number, year, date, title (the heading lines up to the first article / visa / signature), issue, page, edition,
text source, whether the line is in the table of contents, and the acts it amends / repeals (read from the title).
Output (projet-E-agent-juridique/08-journal-officiel-texte/):
  acts-index.jsonl    one line per heading found (occurrence)
  acts.sqlite         tables occurrence, act (one row per distinct act = type class + number + year + edition), twin (FR <-> AR),
                      relation (amends / repeals / completes, from titles)
Usage: ~/venvs/general/bin/python -I act_index.py [--sample N]   (--sample: print N random headings for a hand check)
"""
import argparse, collections, json, os, random, re, sqlite3, unicodedata

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
TAG = re.compile(r"<[^>]+>")

FR_TYPES = [("loi organique", "loi"), ("loi constitutionnelle", "loi"), ("loi d'orientation", "loi"), ("loi d’orientation", "loi"), ("loi", "loi"), ("ordonnance", "ordonnance"),
            ("décret", "décret"), ("decret", "décret"), ("arrêté conjoint", "arrêté"), ("arrêté interministériel", "arrêté"),
            ("arrêté", "arrêté"), ("arrete", "arrêté"), ("décision", "décision"), ("decision", "décision"), ("circulaire", "circulaire"),
            ("délibération", "délibération"), ("deliberation", "délibération")]
AR_TYPES = [("قانون نظامي", "loi"), ("قانون دستوري", "loi"), ("قانون", "loi"), ("أمر قانوني", "ordonnance"), ("امر قانوني", "ordonnance"),
            ("مرسوم", "décret"), ("مقرر مشترك", "arrêté"), ("مقرر", "arrêté"), ("قرار مشترك", "décision"), ("قرار", "décision"),
            ("مداولة", "délibération"), ("تعميم", "circulaire")]
FR_MONTHS = {"janvier": 1, "fevrier": 2, "février": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7, "aout": 8, "août": 8,
             "septembre": 9, "octobre": 10, "novembre": 11, "decembre": 12, "décembre": 12}
AR_MONTHS = {"يناير": 1, "جانفي": 1, "فبراير": 2, "فيفري": 2, "مارس": 3, "ابريل": 4, "أبريل": 4, "إبريل": 4, "افريل": 4, "أفريل": 4,
             "مايو": 5, "ماي": 5, "يونيو": 6, "يونيه": 6, "جوان": 6, "يوليو": 7, "يوليوز": 7, "جويلية": 7, "اغسطس": 8, "أغسطس": 8,
             "أغشت": 8, "اغشت": 8, "غشت": 8, "أوت": 8, "سبتمبر": 9, "شتنبر": 9, "اكتوبر": 10, "أكتوبر": 10, "نوفمبر": 11, "نونبر": 11,
             "دجمبر": 12, "ديسمبر": 12, "دجنبر": 12,
             "دسمبر": 12, "ديسيمبر": 12, "نفمبر": 11, "أغشطس": 8, "اغشطس": 8, "يانير": 1}

NUM = r"(?P<num>[0-9][0-9 ]{0,6}(?:\s*[-–/.]\s*[0-9A-Za-z؀-ۿ.]{1,12}){0,3})"
OCR_LOI = re.compile(r"^(?:OL|OI|L0I|LOl|L01|I\.OI)\s+(?=n\s*[°º˚o])")
PREDATE = re.compile(r"^(\d{1,2}\s*(?:er)?\s+[A-Za-zéûÉÛ]+\s+\d{4})\s+(?=(?:LOI|Loi|ORDONNANCE|Ordonnance|D[ÉE]CRET|D[ée]cret|ARR[ÊE]T[ÉE]|Arr[êe]t[ée])\b)")
BODY = re.compile(r"Assembl[ée]e\s+[Nn]ationale|Le\s+Pr[ée]sident\s+de\s+la\s+R[ée]publique|Comit[ée]\s+[Mm]ilitaire|Le\s+Premier\s+[Mm]inistre|"
                  r"Le\s+Ministre|\bVu\s+l|Article\s+(?:premier|1\s*er|1\b)|الجمعية\s+الوطنية|رئيس\s+الجمهورية|الوزير\s+الأول|بناء\s+على|"
                  r"المادة\s+(?:الأولى|الاولى|1\b)", re.I)
ENACTING = re.compile(r"Assembl[ée]e\s+[Nn]ationale|Le\s+Pr[ée]sident\s+de\s+la\s+R[ée]publique|Comit[ée]\s+[Mm]ilitaire|Le\s+Premier\s+[Mm]inistre|Le\s+Ministre|Vu\s+la", re.I)
FR_HEAD = re.compile(r"^(?P<type>" + "|".join(t for t, _ in FR_TYPES) + r")s?\s+(?:n\s*[°º˚o]\.?|n°|no\.?|numéro)\s*:?\s*" + NUM +
                     r"\s*(?:/\s*\S+\s*)?(?:,\s*)?(?:(?:du|en date du|of)\s+(?P<date>\d{1,2}\s*(?:er)?\s+[a-zéûôè]+\.?\s+\d{4}|\d{1,2}\s*[/.\-]\s*\d{1,2}\s*[/.\-]\s*\d{2,4})|(?=\s*(?:portant|modifiant|fixant|relati|abrogeant|compl[ée]tant|autorisant|instituant|organisant|d[ée]finissant|sur\s+(?!la\s+base)(?:l[ae'’]|les)|concernant|r[ée]glementant|instaurant|cr[ée]ant|approuvant|ratifiant|habilitant|d[ée]terminant|r[ée]gissant|prescrivant|accordant)))",
                     re.I)
AR_HEAD = re.compile(r"^(?P<type>" + "|".join(t for t, _ in AR_TYPES) + r")\s+(?:(?:رقم|عدد)\s*:?\s*)?" + NUM +
                     r"\s*(?:الصادر|صادر|المؤرخ|مؤرخ|بتاريخ)?\s*(?:بتاريخ|في)?\s*(?P<date>\d{1,2}\s+[^\d\s/–\-.:]{3,}\s+\d{4}|\d{1,2}\s*[/.\-]\s*\d{1,2}\s*[/.\-]\s*\d{4}|(?=\s*(?:يتعلق|يتضمن|يقضي|يحدد|يعدل|يلغي|يكمل|المتعلق|المتضمن|المتعلقة|المتضمنة|يتعلّق|بشأن|حول|ينظم|يُنشئ|ينشئ|يمنح|يسمح|يجرم|يطبق|يحسن|يقضى|يلغى)))")
NF_HEAD = re.compile(r"^N\s*[°º˚o]\s*\.?\s*(?P<num>(?P<yy>\d{2})\s*[-–.]\s*\d{1,4})(?:\s*du\s+(?P<date>\d{1,2}\s*(?:er)?\s+[a-zéûô]+\.?\s+\d{4}))?"
                     r"[\sA-Za-z./\-]{0,24}?\s*[—–-]{1,2}\s*(?P<type>loi|ordonnance|d[ée]cret|arr[êe]t[ée]|d[ée]cision)\b"
                     r"(?:\s+du\s+(?P<date2>\d{1,2}\s*(?:er)?\s+[a-zéûô]+\.?\s+\d{4}))?", re.I)
NF_CUT = re.compile(r"^-?\s*(?P<n>\d{3})\s*\.?\s*[—–]\s*(?P<type>LOI|ORDONNANCE|D[ÉE]CRET|D[ÉE]CISION)\b")


class _Cut:
    """NUMFIRST: an NF_CUT match presented like an NF_HEAD match (num = "<issue yy>-<nnn>", no date)."""
    def __init__(self, m, yy):
        self.m, self.yy, self.string = m, yy, m.string

    def group(self, k):
        return f"{self.yy}-{self.m.group('n')}" if k == "num" else (None if k in ("date", "date2", "yy") else self.m.group(k))

    def end(self):
        return self.m.end()


SIGN = re.compile(r"^(?:Fait\s+[àa]\s+)?(?:Nouakchott|Saint[- ]Louis|[A-Z][a-zéè]{2,20})\s*,?\s+le\s+(\d{1,2}\s*(?:er|ᵉʳ)?\s+[A-Za-zéûÉÛ]+\.?\s+\d{4})")
COMMA_HEAD = re.compile(r",\s*(?:portant|fixant|relati|modifiant|abrogeant|compl[ée]tant|autorisant|instituant|cr[ée]ant|d[ée]terminant|"
                        r"r[ée]glementant|organisant|d[ée]finissant|accordant|approuvant|ratifiant|habilitant|concernant|instaurant|r[ée]gissant|"
                        r"prescrivant|nommant|d[ée]clarant|rendant|chargeant|prorogeant|attribuant|d[ée]l[ée]guant)", re.I)
OPEN_END = re.compile(r"(?:\b(?:du|de|des|la|le|les|par|au|aux|et|à|en|notamment)|,)\s*$", re.I)
STOP = re.compile(r"^(article|art\.|le président|le premier ministre|le ministre|vu\b|sur rapport|après avis|décrète|arrête|ordonne|"
                  r"المادة|ان رئيس|إن رئيس|إن الوزير|ان الوزير|إن الوزير الأول|بناء على|بعد|يرسم|يقرر)", re.I)
CUT = re.compile(r"\b(?:ARTICLE|Article|ART\.)\s+(?:PREMIER|premier|1er|1\b|UN)|\bCHAPITRE\s+(?:PREMIER|I\b)|\bTITRE\s+(?:PREMIER|I\b)|المادة\s+(?:الأولى|الاولى|1\b)|الباب\s+الأول|الفصل\s+الأول")
REL = [("abroge", "repeals"), ("abrogeant", "repeals"), ("modifiant", "amends"), ("modifie", "amends"), ("portant modification", "amends"),
       ("complétant", "completes"), ("completant", "completes"), ("يلغي", "repeals"), ("بإلغاء", "repeals"), ("يعدل", "amends"),
       ("بتعديل", "amends"), ("يكمل", "completes"), ("بتكميل", "completes")]
PARTIAL = re.compile(r"\bcertaine?s\b|\bquelques\b|partiel|\bl[’']\s*article|\barticles?\s+\d|\bles\s+articles\b|\bdes\s+articles\b|"
                     r"\balin[ée]a|بعض|المادة|المواد|الفقرة|البند", re.I)
REF = re.compile(r"(loi organique|loi constitutionnelle|loi|ordonnance|décret|decret|arrêté|arrete|القانون النظامي|القانون|الأمر القانوني|المرسوم|المقرر)\s+(?:n\s*°|n°|no|رقم)\s*"
                 r"([0-9]{1,4}\s*[-–/.]\s*[0-9]{1,4}(?:\s*[-–/.]\s*[0-9]{1,4})?|[0-9]{2,5})", re.I)
REF_CLASS = {"loi organique": "loi", "loi constitutionnelle": "loi", "القانون النظامي": "loi", "loi": "loi", "ordonnance": "ordonnance", "décret": "décret", "decret": "décret", "arrêté": "arrêté", "arrete": "arrêté",
             "القانون": "loi", "الأمر القانوني": "ordonnance", "المرسوم": "décret", "المقرر": "arrêté"}


ISSUER = re.compile(r"^(Minist[èe]re|MINIST[ÈE]RE|Pr[ée]sidence de la R|PR[ÉE]SIDENCE DE LA R|Premier Minist|PREMIER MINIST|Secr[ée]tariat G[ée]n[ée]ral du Gouv|"
                    r"وزارة|رئاسة الجمهورية|الوزارة الأولى|الأمانة العامة للحكومة)")
SECTORS = [
    ("Présidence / Premier ministère / Gouvernement", ["présidence", "premier minist", "secrétariat général du gouv", "comité militaire", "رئاسة", "الوزارة الأولى", "الأمانة العامة للحكومة"]),
    ("Justice", ["justice", "العدل"]), ("Défense", ["défense", "الدفاع"]), ("Intérieur / décentralisation", ["intérieur", "الداخلية"]),
    ("Affaires étrangères", ["affaires étrangères", "الشؤون الخارجية", "الخارجية"]),
    ("Finances / budget", ["finances", "budget", "المالية", "الميزانية"]),
    ("Économie / plan / commerce", ["économi", "plan", "commerce", "الاقتصاد", "الشؤون الاقتصادية", "التجارة", "التخطيط", "développement", "التنمية"]),
    ("Pêche / mer", ["pêche", "peche", "maritime", "الصيد"]),
    ("Mines / pétrole / énergie / industrie", ["mines", "pétrole", "énergie", "industrie", "المعادن", "النفط", "الطاقة", "الصناعة"]),
    ("Hydraulique / eau", ["hydraulique", "eau", "المياه"]),
    ("Agriculture / élevage / développement rural", ["développement rural", "agricultur", "élevage", "التنمية الريفية", "الزراعة", "التنمية الحيوانية"]),
    ("Environnement", ["environnement", "البيئة"]),
    ("Équipement / transports", ["équipement", "transport", "التجهيز", "النقل"]),
    ("Habitat / urbanisme / foncier", ["habitat", "urbanisme", "domaines", "patrimoine de l", "الإسكان", "العمران", "العقارات", "أملاك الدولة"]),
    ("Fonction publique / travail", ["fonction publique", "travail", "emploi", "formation des cadres", "formation professionnelle", "الوظيفة العمومية", "الشغل", "التشغيل", "التكوين المهني"]),
    ("Éducation / enseignement / recherche", ["éducation", "enseignement", "التهذيب", "التعليم"]),
    ("Santé / affaires sociales", ["santé", "affaires sociales", "الصحة", "الشؤون الاجتماعية"]),
    ("Culture / communication / affaires islamiques", ["culture", "communication", "information", "islamique", "الثقافة", "الاتصال", "الإعلام", "الشؤون الإسلامية", "التوجيه الإسلامي"]),
    ("Jeunesse / sports", ["jeunesse", "sports", "الشباب", "الرياضة"]),
    ("Postes / télécommunications / numérique", ["postes", "télécommunication", "numérique", "nouvelles technologies", "البريد", "المواصلات", "الرقمي", "التقنيات"]),
    ("Femme / famille / action sociale", ["condition féminine", "famille", "action sociale", "المرأة", "الأسرة"]),
    ("Tourisme / artisanat", ["tourisme", "artisanat", "السياحة", "الصناعة التقليدية"]),
]


def _fold(x):
    x = unicodedata.normalize("NFKD", x.lower())
    x = "".join(ch for ch in x if unicodedata.category(ch) != "Mn")
    return re.sub("[أإآ]", "ا", x).replace("’", "'").replace("ـ", "")


def sector_of(issuer):
    low = _fold(issuer); best = None
    for name, kws in SECTORS:
        for k in kws:
            i = low.find(_fold(k))
            if i >= 0 and (best is None or i < best[0]):
                best = (i, name)
    return best[1] if best else "Autre / non classé"


def norm_ar(s):
    s = unicodedata.normalize("NFKC", s).replace("مر سوم", "مرسوم")
    return re.sub(r"[ًٌٍَُِّْـ]", "", s)


def parse_date(s, lang):
    s = s.strip().lower().replace("1er", "1")
    m = re.match(r"(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{2,4})", s)
    if m:
        d, mo, y = map(int, m.groups()); y = y + 1900 if y < 100 and y > 40 else (y + 2000 if y < 100 else y)
    else:
        m = re.match(r"(\d{1,2})\s*(?:er)?\s+(\S+?)\.?\s+(\d{4})", s)
        if not m:
            return None
        d, mon, y = int(m.group(1)), m.group(2), int(m.group(3))
        mo = (FR_MONTHS if lang == "fr" else AR_MONTHS).get(mon) or (AR_MONTHS if lang == "fr" else FR_MONTHS).get(mon)
        if not mo:
            mo = next((v for k, v in (FR_MONTHS if lang == "fr" else AR_MONTHS).items() if len(mon) > 3 and (k.startswith(mon[:4]) or mon.startswith(k[:4]))), None)
        if not mo:
            return None
    if not (1 <= mo <= 12 and 1 <= d <= 31 and 1940 <= y <= 2026):
        return None
    return f"{y:04d}-{mo:02d}-{d:02d}"


def split_num(num, year):
    """'2019-037' / '037-2019' / '29 - 2011' / '0196/MF' -> (number, year printed or None, suffix)."""
    s = re.sub(r"[\s،؛]+", "", num).replace("–", "-")
    yy0 = {str(int(y))[2:] for y in (year, str(int(year) - 1)) if y and y.isdigit()} if year else set()
    m = re.fullmatch(r"(\d{1,3})\.(\d{3})", s)
    if m and m.group(1) not in yy0:
        s = m.group(1) + m.group(2)
    parts = [p for p in re.split(r"[-/.]", s) if p]
    yr, rest = None, []
    for p in parts:
        if re.fullmatch(r"(19|20)\d{2}", p) and yr is None and len(parts) > 1:
            yr = p
        elif re.fullmatch(r"\d{2}", p) and yr is None and year and len(parts) > 1 and rest and \
                p in {str(int(y))[2:] for y in (year, str(int(year) - 1)) if y.isdigit()}:
            yr = (year if p == year[2:] else str(int(year) - 1))
        else:
            rest.append(p)
    yy = {str(int(y))[2:] for y in (year, str(int(year) - 1)) if y and y.isdigit()} if year else set()
    if yr is None and len(rest) >= 2 and rest[0] in yy and rest[1].isdigit():
        yr = year if rest[0] == year[2:] else str(int(year) - 1); rest = rest[1:]
    n = rest[0].lstrip("0") or "0" if rest and rest[0].isdigit() else (rest[0] if rest else "")
    return n, yr, "/".join(rest[1:])


REL_DATE = re.compile(
    r"(?:\s*/?\s*(?-i:[A-Z]{1,6})\b\.?)*\s*(?:/\s*)?,?\s*(?:du|en date du|الصادر\s+بتاريخ|صادر\s+بتاريخ|الصادر\s+تاريخ|صادر\s+تاريخ|الصادر\s+في|المؤرخ\s+في|بتاريخ)\s*:?\s*"
    r"(\d{1,2}\s*(?:er)?\s+[^\s\d,;،]{3,}\.?\s+\d{4}|\d{1,4}\s*[/.\-]\s*\d{1,2}\s*[/.\-]\s*\d{1,4}|\d{1,2}\s+\d{1,2}\s+\d{2,4})", re.I)


def _rel_norm(t):
    """Printed forms of a title's dates made readable: "1ᵉʳ", «فاتح» (= 1), digits glued to an Arabic month ("19سبتمبر", "فبراير2007"),
    a month cut at a line end ("jan- vier"), a stray hyphen before the year ("janvier -1990")."""
    t = t.replace("ᵉʳ", "er").replace("ᵉ", "e")
    t = re.sub(r"فاتح\s*", "1 ", t)
    t = re.sub(r"(?<=\d)(?=[\u0621-\u064A])|(?<=[\u0621-\u064A])(?=\d)", " ", t)
    t = re.sub(r"(?<=[a-zéû])-\s+(?=[a-zéû])", "", t)
    return re.sub(r"\s-\s*(?=\d{4}\b)", " ", t)


def _rel_date(m, target_year):
    """The date of a REL_DATE match, or None; a numeric date may be d/m/y, y/m/d or "22 2 95"; kept only when its year is the target's
    year (or one off): a date of ANOTHER act cited further on is never taken."""
    s = m.group(1)
    p = [x for x in re.split(r"[\s/.\-]+", s) if x]
    if len(p) == 3 and all(x.isdigit() for x in p):
        a, b, c = (int(x) for x in p)
        if a > 31 or len(p[0]) == 4:
            a, c = c, a
        y = c + (1900 if c > 40 else 2000) if c < 100 else c
        d = f"{y:04d}-{b:02d}-{a:02d}" if 1 <= b <= 12 and 1 <= a <= 31 and 1940 <= y <= 2030 else None
    else:
        d = parse_date(s, "ar" if re.search(r"[\u0600-\u06FF]", s) else "fr")
    if d and target_year and str(target_year).isdigit() and abs(int(d[:4]) - int(target_year)) > 1:
        return None
    return d


def title_relations(title, lang):
    """amends / repeals / completes read from an act's title: only the act named right after the verb (later citations are context)."""
    rels = []
    tl = title.lower()
    for w, kind in REL:
        if w in tl:
            pos = tl.index(w); tt = title.translate(DIG)
            first = next((rm for rm in REF.finditer(tt) if rm.start() >= pos and rm.start() - pos <= 80), None)
            for rm in ([first] if first else []):
                rn, ry, _ = split_num(rm.group(2), None)
                parts = [x for x in re.split(r"\s*[-–/.]\s*", rm.group(2).strip()) if x]
                if ry is None and len(parts) == 2 and all(x.isdigit() for x in parts):
                    a_, b_ = parts
                    if len(a_) == 2 and len(b_) >= 2:
                        ry, rn = ("19" if int(a_) > 40 else "20") + a_, b_.lstrip("0") or "0"
                    elif len(b_) == 2:
                        ry, rn = ("19" if int(b_) > 40 else "20") + b_, a_.lstrip("0") or "0"
                if ry is None:
                    continue
                tail = _rel_norm(tt[rm.end():rm.end() + 260])
                dm = REL_DATE.match(tail)
                td = _rel_date(dm, ry) if dm else None
                if not dm and len(parts) == 2 and all(x.isdigit() for x in parts) and len(parts[0]) == len(parts[1]) == 2:
                    d2m = re.search(r"(\d{1,2})\s*(?:er)?\s+([^\s\d,;،]{3,})\.?\s+(\d{2})(?!\d)", tail[:70])
                    d2 = parse_date(f"{d2m.group(1)} {d2m.group(2)} {'19' if int(d2m.group(3)) > 40 else '20'}{d2m.group(3)}",
                                    "ar" if re.search(r"[\u0600-\u06FF]", d2m.group(2)) else "fr") if d2m else None
                    if d2 and d2[2:4] == parts[1] and d2[:4] != ry:
                        ry, rn, td = d2[:4], parts[0].lstrip("0") or "0", d2
                if dm and td is None and len(parts) == 2 and all(x.isdigit() for x in parts) and len(parts[0]) == len(parts[1]) == 2:
                    d2 = _rel_date(dm, None)
                    if d2 and d2[2:4] == parts[1] and d2[:4] != ry:
                        ry, rn, td = d2[:4], parts[0].lstrip("0") or "0", d2
                k2 = "amends" if kind == "repeals" and PARTIAL.search(tt[pos:rm.start()]) else kind
                rels.append({"kind": k2, "target_class": REF_CLASS.get(rm.group(1).lower(), rm.group(1).lower()), "target_number": rn,
                             "target_year": ry, "target_date": td, "target_text": tail[:220]})
            break
    return rels


def heading_lines(text):
    t = TAG.sub(" ", text).translate(DIG)
    return [re.sub(r"^[\s#*>|•\-–]+", "", l).strip() for l in t.split("\n")]


def scan_page(fn, page, lang, year, issue, src, text, state=None):
    L = heading_lines(text); out = []
    state = state if state is not None else {}
    if not str(year or "").isdigit():
        m0 = re.search(r"jo-+(\d{4})-(\d+)", fn); year, issue = (m0.group(1), issue or m0.group(2)) if m0 else (year, issue)
    for i, l in enumerate(L):
        if l and len(l) < 140 and ISSUER.match(l):
            nxt = L[i + 1] if i + 1 < len(L) else ""
            head = l + (" " + nxt if nxt and len(l) < 70 and not (FR_HEAD.match(nxt) or AR_HEAD.match(norm_ar(nxt))) and len(nxt) < 70 else "")
            state["issuer"] = re.sub(r"\s+", " ", head).strip(" -–.")
            continue
        if not l or len(l) < 12:
            continue
        if lang == "fr" and OCR_LOI.match(l) and ENACTING.search(" ".join(L[i + 1:i + 4])):
            l = OCR_LOI.sub("LOI ", l, count=1)
        ll = norm_ar(l) if lang == "ar" else l
        cand = ll if lang == "ar" else ll
        m = (AR_HEAD if lang == "ar" else FR_HEAD).match(cand)
        if not m and i + 1 < len(L):
            nxt = norm_ar(L[i + 1]) if lang == "ar" else L[i + 1]
            m = (AR_HEAD if lang == "ar" else FR_HEAD).match(cand + " " + nxt)
            if m and m.end() <= len(cand):
                m = None
        predate = None
        if not m and lang == "fr":
            pm = PREDATE.match(ll)
            if pm and ENACTING.search(" ".join(L[i + 1:i + 4])):
                m = FR_HEAD.match(ll[pm.end():]) or (FR_HEAD.match(ll[pm.end():] + " " + L[i + 1]) if i + 1 < len(L) else None)
                if m:
                    predate = parse_date(pm.group(1), "fr"); l = ll[pm.end():]; ll = l
        nf = None
        if not m and lang == "fr":
            nf = NF_HEAD.match(ll)
            if nf and str(year).isdigit() and int(year) - 1 <= 1900 + int(nf.group("yy")) <= int(year):
                m = nf; predate = parse_date(nf.group("date2"), "fr") if nf.group("date2") else None
            else:
                nf = None
                nc = NF_CUT.match(ll) if str(year).isdigit() and 1957 <= int(year) <= 1962 else None
                if nc:
                    m = nf = _Cut(nc, str(year)[2:])
        if not m:
            m2 = (FR_HEAD if lang == "ar" else AR_HEAD).match(norm_ar(l) if lang != "ar" else l)
            if not m2:
                continue
            m, hl = m2, ("fr" if lang == "ar" else "ar")
        else:
            hl = lang
        tname = m.group("type").lower()
        tclass = dict(FR_TYPES if hl == "fr" else AR_TYPES).get(tname, tname)
        if "orientation" in tname and (not l[:1].isupper() or (i > 0 and L[i - 1] and OPEN_END.search(L[i - 1]))):
            continue
        rule = "nf" if nf else ("orient" if "orientation" in tname else None)
        if hl == "ar" and not m.group("date") and re.match(r"\s*(?:يسمح|يجرم|يطبق|يحسن|يقضى|يلغى)", m.string[m.end():]):
            rule = "arverb"
        date = parse_date(m.group("date"), hl) if m.group("date") else predate
        if hl == "ar" and not re.search(r"(?:رقم|عدد)", m.group(0)) and not date:
            continue
        num, yr, suffix = split_num(m.group("num"), date[:4] if date else (str(year) if str(year).isdigit() else None))
        if not num or not num[0].isdigit():
            continue
        title = l[m.end():] if m.end() <= len(l) else ""
        t0 = i + 1
        if rule == "orient" and m.end() > len(l) and i + 1 < len(L):
            title, t0 = (l + " " + L[i + 1])[m.end():], i + 2
        for nxt in L[t0:i + 8]:
            if not nxt or STOP.match(nxt) or (FR_HEAD.match(nxt) or AR_HEAD.match(norm_ar(nxt))) or NF_HEAD.match(nxt) or len(title) > 450:
                break
            title += " " + nxt
        title = re.sub(r"\s+", " ", title).strip(" ./-:" + ("،," if hl == "ar" else ""))
        if not title and re.search(r"[.;,]\s*$", l) and not nf:
            continue
        title = CUT.split(title)[0].strip(" ./-:")
        title = re.sub(r"^(?:\d{1,4}\s*[-–/]\s*)?(?:\d{2,4})?\s*[-–/]?\s*(?=\D)", "", title) if re.match(r"^\d", title) else title
        body = bool(BODY.search(" ".join(L[i + 1:i + 9])))
        if hl == "fr" and COMMA_HEAD.match(title) and body and l[:1].isupper() and not (i > 0 and L[i - 1] and OPEN_END.search(L[i - 1])):
            title = title.lstrip(", ")
            rule = "comma"
            g5 = re.sub(r"\s", "", m.group("num"))
            if date and re.fullmatch(r"\d{5}", g5) and g5[:2] == date[2:4]:
                num, yr, suffix = split_num(f"{g5[:2]}-{g5[2:]}", date[:4])
        if hl == "fr" and re.match(r"^[,;:)\]]|^(?:et|les|des|de|la|le|du|au|aux|en|ou)\s", title):
            continue
        contents = (date is None and page <= 4) or bool(re.search(r"\.{4,}|…{2,}", l + title)) or bool(re.search(r"\s\d{1,4}$", title) and len(title) < 200 and "..." in text)
        if nf and not title:
            k_ = next((k_ for k_ in range(i + 1, min(len(L), i + 16)) if re.match(r"(?:Article\s+premier|ARTICLE\s+PREMIER|Art\.\s*1(?:er)?\b)", L[k_] or "")), None)
            if k_ is not None:
                a1 = " ".join(x for x in L[k_:k_ + 6] if x)
                a1 = re.sub(r"^(?:Article\s+premier|ARTICLE\s+PREMIER|Art\.\s*1(?:er)?)\s*\.?\s*[—–-]?\s*", "", a1)
                title = "(sans titre imprimé) " + re.split(r"(?<=[a-zé)])\.\s", a1)[0][:200]
        if nf:
            j = next((j for j in range(i + 1, min(len(L), i + 26)) if L[j] and (NF_HEAD.match(L[j]) or FR_HEAD.match(L[j]))), min(len(L), i + 26))
            body = bool(BODY.search(" ".join(L[i + 1:j])))
            contents = bool(re.search(r"\.{4,}|…{2,}", l + title)) or not body
        rels = title_relations(title, hl)
        out.append({"file": fn, "page": page, "edition": "ar" if fn.endswith("-ar.pdf") else "fr", "heading_lang": hl, "issue": issue,
                    "issue_year": year, "text_source": src, "type": tname, "type_class": tclass, "number": num,
                    "number_year": yr or (date[:4] if date else None), "suffix": suffix, "date": date, "title": title[:600],
                    "in_contents": contents, "relations": rels, "heading": l[:300], "body": body,
                    "issuer": state.get("issuer"), "sector": sector_of(state.get("issuer") or ""), "line": i, "nf": bool(nf), "rule": rule})
    return out


SPLIT_DAYS = 3


def day_no(s):
    """ISO date -> day number; an impossible printed or misread day (1989-02-30) is clamped to the month's last day."""
    import calendar, datetime
    y, m, d = (int(x) for x in s.split("-"))
    return datetime.date(y, m, min(d, calendar.monthrange(y, m)[1])).toordinal()


def title_words(t):
    t = unicodedata.normalize("NFKD", (t or "").lower()); t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
    return re.findall(r"[a-zء-ي]{3,}", t.replace("’", "'"))


def same_title(a, b):
    """Same act if the first 6 title words of one are (OCR-fuzzily, ratio >= 0.8) in the other, either way, for >= 60% (df2_adopt.same_title,
    symmetric). None when a title has no word."""
    import difflib
    def one(x, y):
        A, B = title_words(x), title_words(y)[:6]
        if not A or not B:
            return None
        return sum(1 for w in B if w in A or any(difflib.SequenceMatcher(None, w, z).ratio() >= 0.8 for z in A)) / len(B) >= 0.6
    r1, r2 = one(a, b), one(b, a)
    return None if r1 is None or r2 is None else (r1 or r2)


def printed(o, pubkey):
    """A real printed heading: not a contents line, heading form, the act's text follows, in the edition's language."""
    return not o["in_contents"] and not pubkey(o)[1] and bool(o.get("body")) and o["heading_lang"] == o["edition"]


def sign_date(o, lines, heads, pub=None):
    """NUMFIRST: date of the first signature line after a number-first heading, before the next heading of its issue (at most 30 pages on);
    kept only when its year is the number's year (an annexed convention "Fait à Paris, le …" of another year is never taken) and it is not
    after the issue's date (pub = the base's issue table, read with the anchor: loi 61-112 reads "le 20 juin 1961" in JO 62 of 13 June 1961;
    the contents and every citing act say 12 June)."""
    for pg in range(o["page"], o["page"] + 30):
        L = lines.get((o["file"], pg))
        if L is None:
            return None
        for j in range(o["line"] + 1 if pg == o["page"] else 0, len(L)):
            if (pg, j) in heads:
                return None
            m = SIGN.match(L[j])
            if m:
                d = parse_date(m.group(1).replace("ᵉʳ", "er"), "fr")
                return d if d and d[:4] == str(o["number_year"]) and not (pub and d > pub) else None
    return None


def split_groups(L, main, pubkey):
    """SPLIT: the occurrence groups of one key that are OTHER acts than the main heading's act (see main())."""
    dated = sorted((o for o in L if o["date"] and not o["in_contents"]), key=lambda o: o["date"])
    groups = []
    for dc in _date_runs(dated):
        sub, rest = [], []
        for o in sorted(dc, key=pubkey):
            if printed(o, pubkey) or o is main:
                g = next((g for g in sub if same_title(g[0]["title"], o["title"]) is not False), None)
                g.append(o) if g else sub.append([o])
            else:
                rest.append(o)
        if not sub:
            sub = [rest]
        else:
            for o in rest:
                next((g for g in sub if same_title(g[0]["title"], o["title"])), sub[0]).append(o)
        groups += sub
    out = []
    for g in groups:
        if any(o is main for o in g):
            continue
        head = min(g, key=pubkey)
        if pubkey(head)[1]:
            continue
        st = same_title(main["title"], head["title"])
        if st and main["date"] and head["date"] and len(main["date"]) == len(head["date"]) == 10 and \
                sum(x != y for x, y in zip(main["date"], head["date"])) == 1:
            continue
        if main["date"]:
            if any(abs(day_no(main["date"]) - day_no(x["date"])) <= SPLIT_DAYS for x in g) and (st is not False or not any(printed(o, pubkey) for o in g)):
                continue
        elif st is not False:
            continue
        out.append(g)
    return out


def _date_runs(dated):
    runs = []
    for o in dated:
        if runs and day_no(o["date"]) - day_no(runs[-1][-1]["date"]) <= SPLIT_DAYS:
            runs[-1].append(o)
        else:
            runs.append([o])
    return runs


def issue_base(f):
    return re.sub(r"(?:-ar|-fr)?(?:-pdf)?\.pdf$", "", f or "")


def pair_twins(acts):
    """FR <-> AR twins. A (type, number, year) with one act per edition: paired by key, as before. With split acts on either side: an act
    is paired with the other edition's act of the same (type, number, year) printed in the same issue, else dated within 3 days (closest
    first); a split act is never paired by key equality alone. If both plain acts stay unpaired they are paired as before."""
    grp = collections.defaultdict(lambda: {"fr": [], "ar": []})
    for k, v in acts.items():
        if k[3]:
            grp[(k[1], k[2], k[3])][k[0]].append(k)
    out = []
    for t, g in grp.items():
        if not g["fr"] or not g["ar"]:
            continue
        if len(g["fr"]) == 1 and len(g["ar"]) == 1 and len(g["fr"][0]) == 4 and len(g["ar"][0]) == 4:
            out.append((t, g["fr"][0], g["ar"][0])); continue
        cand = []
        for f in g["fr"]:
            for a in g["ar"]:
                F, A = acts[f], acts[a]
                same_issue = issue_base(F["file"]) == issue_base(A["file"])
                gap = abs(day_no(F["date"]) - day_no(A["date"])) if F["date"] and A["date"] else None
                if same_issue or (gap is not None and gap <= SPLIT_DAYS):
                    cand.append((not same_issue, gap if gap is not None else 99, len(f) + len(a), f, a))
        used = set()
        for *_, f, a in sorted(cand):
            if f not in used and a not in used:
                out.append((t, f, a)); used |= {f, a}
        pf, pa = ("fr",) + t, ("ar",) + t
        if pf in acts and pa in acts and pf not in used and pa not in used:
            out.append((t, pf, pa))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--sample", type=int, default=0); a = ap.parse_args()
    anchor, issue_pub = {}, {}
    apath = os.environ.get("SANAD_ACT_ANCHOR") or (os.path.join(D, "legal_graph.sqlite") if os.path.exists(os.path.join(D, "legal_graph.sqlite")) else "")
    if apath == "none":
        print("act_index: SANAD_ACT_ANCHOR=none: no id anchor (first build only)")
    elif not apath or not os.path.exists(apath):
        raise SystemExit("act_index: no id anchor (legal_graph.sqlite of the base). Set SANAD_ACT_ANCHOR=<path to legal_graph.sqlite>, "
                         "or SANAD_ACT_ANCHOR=none for a first build without a base.")
    else:
        _B = sqlite3.connect(f"file:{apath}?mode=ro", uri=True)
        anchor = {r[0]: r[1:] for r in _B.execute("select act_id, file, page, date from work where act_id not like '%@%'")}
        if _B.execute("select 1 from sqlite_master where name='issue'").fetchone():
            issue_pub = {f: d for f, d in _B.execute("select file, pub_date from issue") if d}
        print(f"act_index: ids anchored on {apath} ({len(anchor)} acts)")
    g = sqlite3.connect(f"file:{os.path.join(D, 'gazette.sqlite')}?mode=ro", uri=True)
    occ = []; state = {}; cur = None
    nf_lines, nf_files = {}, set()
    for fn, p, lang, year, issue, src, text in g.execute("select file, page, lang, year, issue, text_source, text from page order by file, page"):
        if fn != cur:
            cur, state = fn, {}
        if text and fn.startswith("mauritanie-jo"):
            lang = "ar" if fn.endswith("-ar.pdf") else "fr"
            found = scan_page(fn, p, lang, year, issue, src, text, state)
            occ.extend(found)
            if fn in nf_files or any(o["rule"] in ("nf", "orient") for o in found):
                nf_files.add(fn); nf_lines[(fn, p)] = heading_lines(text)
    heads = collections.defaultdict(set)
    for o in occ:
        if not o["in_contents"] and o["file"] in nf_files:
            heads[o["file"]].add((o["page"], o["line"]))
    def pubkey(o):
        h = (o["heading"] or "").lstrip()
        if o["heading_lang"] == "ar":
            form = not re.match(r"^(?:و\s*)?(?:ال|بال|لل)", norm_ar(h))
        else:
            form = h[:1].isupper()
        iss = int(re.sub(r"\D.*", "", str(o["issue"] or "")) or 99999) if re.match(r"\d", str(o["issue"] or "")) else 99999
        return (o["in_contents"], not form, int(o["issue_year"]) if str(o["issue_year"] or "").isdigit() else 9999, iss, not o.get("body"), -len(o["title"]))
    by_key, n_occ = collections.defaultdict(list), collections.Counter()
    for o in occ:
        k = (o["edition"], o["type_class"], o["number"], o["number_year"])
        n_occ[k] += 1; by_key[k].append(o)
    aid = lambda k: f"{k[0]}:{k[1]}:{k[2]}-{k[3]}" + (k[4] if len(k) > 4 else "")
    acts, split_stats, alias, how = {}, collections.Counter(), [], {}
    for k, L in by_key.items():
        main = None
        a0 = anchor.get(aid(k))
        if a0:
            at = [o for o in L if (o["file"], o["page"]) == (a0[0], a0[1])]
            main = min(at, key=lambda o: (o["date"] != a0[2], pubkey(o))) if at else None
            how[aid(k)] = "anchored" if main else "anchor heading not found (best by pubkey)"
            if main and not printed(main, pubkey):
                pr = [o for o in L if o["file"] == main["file"] and o.get("rule") and printed(o, pubkey)]
                if len(pr) == 1:
                    main = pr[0]; how[aid(k)] = "re-anchored on its printed heading (same issue)"
        elif anchor:
            how[aid(k)] = "not in the anchor base"
        main = main or min(L, key=pubkey)
        acts[k] = dict(main); acts[k]["occurrences"] = n_occ[k]; alias.append((aid(k), aid(k)))
        if main.get("rule") in ("nf", "orient") and not main["date"]:
            acts[k]["date"] = sign_date(main, nf_lines, heads[main["file"]], issue_pub.get(main["file"]))
            split_stats["number-first act " + ("dated by its signature line" if acts[k]["date"] else "without a signature date")] += 1
        used = {}
        for grp in split_groups(L, main, pubkey):
            b = min(grp, key=pubkey)
            if b["heading_lang"] != b["edition"]:
                split_stats["group not split: heading in the other language"] += 1; continue
            sfx = "@" + b["date"]; i = 1
            while sfx in used:
                i += 1; sfx = f"@{b['date']}~{i}"
            used[sfx] = 1
            acts[k + (sfx,)] = dict(b); acts[k + (sfx,)]["occurrences"] = len(grp); alias.append((aid(k), aid(k + (sfx,))))
            split_stats[f"split {k[0]} {k[1]}"] += 1
    split_stats.update(collections.Counter(how.values()))
    twins = pair_twins(acts)
    with open(os.path.join(D, "acts-index.jsonl"), "w", encoding="utf-8") as f:
        for o in occ:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    db = os.path.join(D, "acts.sqlite")
    if os.path.exists(db):
        os.replace(db, db + ".prev")
    c = sqlite3.connect(db)
    c.executescript("""
create table occurrence(file, page int, edition, heading_lang, issue, issue_year, text_source, type, type_class, number, number_year, suffix, date, title, in_contents int, heading, issuer, sector, line int);
create table act(act_id primary key, edition, type_class, number, number_year, date, title, file, page, issue, text_source, occurrences int, issuer, sector, line int);
create table twin(type_class, number, number_year, act_id_fr, act_id_ar, date_fr, date_ar, same_date int);
create table relation(act_id, kind, target_class, target_number, target_year, target_date);
create virtual table act_fts using fts5(title, act_id unindexed, tokenize='unicode61 remove_diacritics 2');
""")
    c.executemany("insert into occurrence values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  [(o["file"], o["page"], o["edition"], o["heading_lang"], o["issue"], o["issue_year"], o["text_source"], o["type"], o["type_class"],
                    o["number"], o["number_year"], o["suffix"], o["date"], o["title"], int(o["in_contents"]), o["heading"], o["issuer"], o["sector"], o["line"]) for o in occ])
    c.executemany("insert into act values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  [(aid(k), k[0], k[1], k[2], k[3], v["date"], v["title"], v["file"], v["page"], v["issue"], v["text_source"], v["occurrences"],
                    v["issuer"], v["sector"], v["line"]) for k, v in acts.items()])
    c.executemany("insert into twin values (?,?,?,?,?,?,?,?)",
                  [(t[0], t[1], t[2], aid(f), aid(r), acts[f]["date"], acts[r]["date"], int(acts[f]["date"] == acts[r]["date"])) for t, f, r in twins])
    c.execute("create table act_alias(alias, act_id)"); c.executemany("insert into act_alias values (?,?)", alias)
    c.execute("create index act_alias_a on act_alias(alias)")
    c.execute("create table act_anchor(act_id, how)"); c.executemany("insert into act_anchor values (?,?)", sorted(how.items()))
    c.executemany("insert into relation values (?,?,?,?,?,?)",
                  [(aid(k), r["kind"], r["target_class"], r["target_number"], r["target_year"], r.get("target_date")) for k, v in acts.items() for r in v["relations"]])
    c.executemany("insert into act_fts(title, act_id) values (?,?)", [(v["title"], aid(k)) for k, v in acts.items()])
    c.execute("create table page_twin(fr_file, fr_page int, ar_file, ar_page int)")
    c.executemany("insert into page_twin values (?,?,?,?)", sorted({(acts[f]["file"], acts[f]["page"], acts[r]["file"], acts[r]["page"]) for _, f, r in twins}))
    c.execute("create index rel_t on relation(target_class, target_number, target_year)"); c.execute("create index act_fp on act(file, page)")
    c.commit()
    tc = collections.Counter((k[0], k[1]) for k in acts)
    print(f"headings found: {len(occ)} (table of contents: {sum(o['in_contents'] for o in occ)}); distinct acts: {len(acts)}")
    print("by edition and type:", dict(sorted(tc.items())))
    print(f"with a date: {sum(1 for v in acts.values() if v['date'])}; FR<->AR twins: {len(twins)} "
          f"(same date in both: {sum(1 for _, f, r in twins if acts[f]['date'] == acts[r]['date'])}); relations: {sum(len(v['relations']) for v in acts.values())}")
    print("split (one key, several acts):", json.dumps(dict(sorted(split_stats.items())), ensure_ascii=False))
    if a.sample:
        random.seed(11)
        for o in random.sample([o for o in occ if not o["in_contents"]], a.sample):
            print(json.dumps({k: o[k] for k in ("file", "page", "text_source", "type_class", "number", "number_year", "date", "title")}, ensure_ascii=False)[:400])


if __name__ == "__main__":
    main()
