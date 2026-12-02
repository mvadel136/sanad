"""Deterministic false-positive filters for the cross-article candidates (plan B3, stage 1.5 -- BEFORE any paid judge).
FREE: no model calls. Read-only on every database (sqlite mode=ro). Evidence and counts: FALSE-POSITIVE-ANATOMY-2026-11-29.md.

Each trap family found by hand-reading a stratified sample of 92 candidates is turned into a pure function here.
`classify_*()` return a list of trap codes for one candidate record; an empty list = survives to the judge.
Pure functions take plain values (strings, dicts, sets); only the `load_ctx()` section touches the databases.

Run:
  ~/venvs/general/bin/python ca_filters.py            # self-test on the hand-labelled sample (precision before/after)
  ~/venvs/general/bin/python ca_filters.py --full     # + counts over the FULL candidate files
"""
import re, sys, json, hashlib, collections
from datetime import date as _date

import ca_common as C
from ca2_contradiction import DUR, MONEY, PCT, FR_NUM, AR_DIG, to_days

OUGUIYA_START = "1973-06-29"
NEW_UM_START = "2018-01-01"


def currency_era(act_date, unit_text=""):
    """-> 'CFA' | 'UM_OLD' | 'UM_NEW' | None. DF2 F5 (30 Nov): the shared rule currency.era (printed unit first: "Ouguiya nouvelle", «أوقية
    جديدة», A-UM / N-UM; "jours francs" is not money; francs after 1973 and foreign units are not converted -> None; an unlabelled amount of
    1 Jan-30 Jun 2018 is ambiguous -> None)."""
    import currency
    e, _ = currency.era(act_date, unit_text)
    return e if e in ("CFA", "UM_OLD", "UM_NEW") else None


def to_new_um(value, era):
    """Express an amount in NEW ouguiyas (MRU). CFA -> /5 -> old UM -> /10 -> new UM."""
    if era == "CFA":
        return value / 50.0
    if era == "UM_OLD":
        return value / 10.0
    return float(value)


FR_UNITS = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10,
            "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16, "vingt": 20, "trente": 30,
            "quarante": 40, "cinquante": 50, "soixante": 60, "cent": 100, "cents": 100}
FR_MULT = {"mille": 1_000, "million": 1_000_000, "millions": 1_000_000, "milliard": 1_000_000_000, "milliards": 1_000_000_000}
WORD_MONEY = re.compile(r"((?:(?:%s)[\s-]+)+)(?:d.)?\s*(?:ouguiya|um\b|mro|mru|francs?)" % "|".join(sorted(list(FR_UNITS) + list(FR_MULT), key=len, reverse=True)), re.I)


def fr_words_to_int(words):
    """'quatre millions' -> 4_000_000; 'quatre cent mille' -> 400_000; 'neuf milliards cinquante neuf millions' -> 9_059_000_000."""
    total, cur = 0, 0
    for w in re.split(r"[\s-]+", C.norm(words)):
        if w in FR_UNITS:
            cur = (cur or 1) * 100 if w.startswith("cent") else cur + FR_UNITS[w]
        elif w in FR_MULT:
            if FR_MULT[w] == 1_000:
                cur = (cur or 1) * 1_000
            else:
                total += (cur or 1) * FR_MULT[w]
                cur = 0
    return total + cur


def money_values(text):
    """all money amounts in a text: digits ('400.000 ouguiyas', '4 800 UM') AND French number words ('quatre millions d'ouguiyas')."""
    t = re.sub(r"\(\s*([\d .]+?)\s*\)\s*", r" \1 ", (text or "").translate(AR_DIG))
    out = {v for _, _, v in typed_money(t)}
    for m in WORD_MONEY.finditer(t):
        v = fr_words_to_int(m.group(1))
        if v:
            out.add(v)
    return out


def money_cross_era(a_date, b_date):
    ea, eb = currency_era(a_date), currency_era(b_date)
    return bool(ea and eb and ea != eb)


def money_equal_after_conversion(va, ea, vb, eb, tol=0.005):
    x, y = to_new_um(va, ea), to_new_um(vb, eb)
    return x > 0 and abs(x - y) <= tol * max(x, y)


CLOCK = re.compile(r"(?:\b[àa]|\bjusqu.?[àa]|\bentre|\bd[eè]s|\bvers)\s+(?:\d{1,2})\s*(?:h\b|heures?\b)(?!\s*(?:apr[eè]s|suivant|qui suivent|avant|de\s+(?:la|sa|leur)))"
                   r"|\b\d{1,2}\s*heures?\s*(?:du matin|du soir|pr[ée]cises)|\bz[ée]ro\s*heure|\b0\s*heure", re.I)
ROLE_RX = [
    ("prison", r"emprisonn|prison|r[ée]clusion|d[ée]tention|travaux forc|الحبس|السجن"),
    ("periodicity", r"tous les|toutes les|une fois (?:par|tous)|chaque|p[ée]riodicit|se r[ée]unit|sessions?\s+ordinaires?"),
    ("term_of_office", r"mandat|[ée]lus? pour|nomm[ée]s? pour|renouvelable|عهدة|مأمورية"),
    ("age", r"\b[âa]g[ée]s?\b|\b[âa]ge\b|r[ée]volus"),
    ("probation", r"\bstage|\bessai|probatoire|titularis"),
    ("validity", r"valable|validit[ée]|expir|dur[ée]e de vie|p[ée]remption"),
    ("prescription", r"prescri"),
    ("transitional", r"entr[ée]e? en (?:vigueur|application)|[àa] compter de (?:la publication|l.entr[ée]e en vigueur|la date de (?:publication|signature))|mise en conformit|se conformer|transitoire|r[ée]gularis"),
    ("seniority", r"anciennet|exp[ée]rience|services effectifs"),
    ("leave", r"\bcong[ée]"),
    ("sanction", r"suspension|interdiction|exclusion|retrait|radiation|privation|mise [àa] pied"),
]
ROLE_RX = [(r, re.compile(x, re.I)) for r, x in ROLE_RX]


def duration_role(before, matched=""):
    s = (before or "")[-70:] + " " + (matched or "")
    for role, rx in ROLE_RX:
        if rx.search(s):
            return role
    return "deadline"


def months_key(days):
    """Compare durations in MONTHS so '12 mois' (360 d) == '1 an' (365 d), '24 mois' == '2 ans', '6 mois' == 180 d."""
    d = float(days)
    if d >= 28:
        for unit in (365.0, 30.0):
            m = d / unit * (12 if unit == 365.0 else 1)
            if abs(m - round(m)) < 1e-6:
                return ("m", int(round(m)))
    return ("d", round(d, 3))


_NW = (r"(?:z[ée]ro|une?|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|treize|quatorze|quinze|seize|vingts?|trente|"
       r"quarante|cinquante|soixante|cents?|mille|millions?|milliards?|et)")
PAREN_NUM = re.compile(r"\b" + _NW + r"(?:[\s\-]+" + _NW + r")*\s*\(\s*(\d[\d .]{0,15}?)\s*\)\s*(?=[A-Za-zÀ-ÿ])", re.I)


def unparen(text):
    """'six (6) mois' -> '6 mois', 'cinq cent mille (500 000) ouguiyas' -> '500 000 ouguiyas'. Modern Mauritanian drafting writes
    numbers twice; the detector's regexes need digit/word IMMEDIATELY before the unit, so they silently missed every such value."""
    return PAREN_NUM.sub(lambda m: m.group(1) + " ", (text or "").translate(AR_DIG))


def typed_durations(text):
    """-> set of (role, months_key) for every duration in a card item / article text; clock times are dropped."""
    t = unparen(text)
    out = set()
    for m in DUR.finditer(t):
        if m.group(2).lower().startswith("heure") and CLOCK.search(t[max(0, m.start() - 12):m.end() + 25]):
            continue
        raw = m.group(1).lower()
        n = FR_NUM.get(raw)
        if n is None:
            try:
                n = int(raw)
            except ValueError:
                continue
        d = to_days(n, m.group(2))
        if d is None:
            continue
        out.add((duration_role(t[max(0, m.start() - 70):m.start()], m.group(0)), months_key(d)))
    return out


MONEY_ROLE = [("fine", r"amende|puni|peine|p[ée]nalit|sanction|غرامة|يعاقب"),
              ("threshold", r"n.exc[eè]de pas|inf[ée]rieur|sup[ée]rieur|plafond|seuil|au moins|minimum|maximum|ne d[ée]passe"),
              ("fee", r"redevance|taxe|droit|frais|tarif|prix|capital|caution|cotisation|indemnit|salaire|solde|montant|إتاوة|رسوم")]
MONEY_ROLE = [(r, re.compile(x, re.I)) for r, x in MONEY_ROLE]


def money_role(before):
    for role, rx in MONEY_ROLE:
        if rx.search((before or "")[-80:]):
            return role
    return "other"


def typed_money(text):
    """-> set of (role, unit_label, int value). Captures BOTH ends of 'de X a Y UM' ranges (the detector kept only Y)."""
    t = unparen(text)
    out = set()
    for m in MONEY.finditer(t):
        val = re.sub(r"[\s .]", "", m.group(1))
        if not val.isdigit():
            continue
        role = money_role(t[max(0, m.start() - 80):m.start()])
        out.add((role, m.group(2), int(val)))
        lo = re.search(r"(\d[\d .]{0,12}\d|\d)\s*(?:[àa]|إلى)\s*$", t[max(0, m.start() - 25):m.start()])
        if lo:
            v2 = re.sub(r"[\s .]", "", lo.group(1))
            if v2.isdigit():
                out.add((role, m.group(2), int(v2)))
    return out


NOTAMMENT = re.compile(r"notamment|en particulier|خاصة|خصوصا|الخصوص|بالأخص", re.I)
ARTICLE_NAMED = re.compile(r"(?:notamment|en particulier|خاصة|خصوصا|الخصوص)\W{0,12}(?:les?\s+|l[’']\s*)?(?:dispositions?\s+de\s+l[’']\s*)?(?:articles?|alin[ée]as?|المادة|المواد|الفقرة)\b", re.I)
REPLACE_ACT = re.compile(r"(?:abroge|abrogeant)?\s*(?:et\s+)?rempla\w*\s+(?:la|le|l[’'])\s*(?:loi|d[ée]cret|ordonnance|arr[êe]t[ée])"
                         r"|(?:ي|و)?(?:يحل|تحل)\s+محل\s+(?:القانون|المرسوم|الأمر|المقرر)", re.I)
ART_AMEND = re.compile(r"\bl[’']\s*article|\barticles?\s+\d|المادة|المادتين|المواد", re.I)


def dehyphen(t):
    """OCR line-break hyphenation: "l'ordon- nance", "con-\ntraires" -> "l'ordonnance", "contraires"."""
    return re.sub(r"(\w)-\s+(\w)", r"\1\2", t or "")


def effective_mode(kind, quote, target_article=""):
    """Legal effect of one event on its TARGET act:
      'full'      express repeal, or 'abroge ... toutes dispositions contraires, NOTAMMENT <act X>' (names the whole act),
                  or an 'amends' event whose quote says the act is REPLACED ('remplace la loi n° ...', 'ويحل محل القانون');
      'articles'  only named articles are repealed/replaced;  'contrary' generic contrary-provisions clause;
      'amend'     ordinary amendment/completion; None for other kinds."""
    k = (kind or "").replace("_unverified", "")
    q = re.sub(r"^\s*(?:المادة\s*\d+\s*[-:.–]?|article\s+(?:\d+|premier)\s*[-:.–—]?|art\.?\s*\d+\s*\.?\s*[-:.–—]?)\s*", "",
               quote or "", flags=re.I)
    if k == "repeals":
        return "articles" if (target_article or "").strip() else "full"
    if k == "repeals_contrary":
        q = dehyphen(q)
        if (target_article or "").strip() or ARTICLE_NAMED.search(q):
            return "articles"
        if NOTAMMENT.search(q):
            return "full"
        if (not re.search(r"contrair|المخالف|مخالف", q) and re.search(r"abrog|يلغي|يلغى|تلغى", q, re.I)
                and not ART_AMEND.search(q) and not re.search(r"en ce qui concerne|فيما يخص", q)):
            return "full"
        return "contrary"
    if k in ("amends", "completes"):
        if k == "amends" and REPLACE_ACT.search(q):
            head = q[:REPLACE_ACT.search(q).start()]
            if not ART_AMEND.search(head[-80:]):
                return "full"
        return "amend"
    return None


def event_quote(source):
    s = source or ""
    if s.startswith("{"):
        try:
            return json.loads(s).get("quote", "")
        except Exception:
            return s
    return s


def build_event_index(rows, meta):
    """rows: (kind, act_id, tclass, tnum, tyear, target_article, date, source, target_date).
    -> by_target[cnc] = [(date, acting_cnc, mode)], links[(cncA, cncB)] = set(kinds/modes) both directions handled by caller.
    Homonym guard (same rule as legal_graph.status_at): an event whose stated target date is > 3 days from the work's
    date concerns another act with the same number -> ignored."""
    date_of = {}
    for aid, m in meta.items():
        if m.get("date"):
            date_of.setdefault(C.cnc(aid), m["date"])
    by_target = collections.defaultdict(list)
    links = collections.defaultdict(set)
    for kind, aid, tc, tn, ty, tart, d, src, tdate in rows:
        if not (tc and tn):
            continue
        tgt = f"{tc}:{tn}-{ty}"
        wd = date_of.get(tgt)
        if tdate and wd:
            try:
                if abs((_date.fromisoformat(tdate) - _date.fromisoformat(wd)).days) > 3:
                    continue
            except ValueError:
                pass
        mode = effective_mode(kind, event_quote(src), tart)
        if not mode:
            continue
        acting = C.cnc(aid)
        by_target[tgt].append((d or date_of.get(acting) or "", acting, mode))
        links[(acting, tgt)].add(mode)
    return by_target, links


def full_repeal_date(cnc_key, by_target):
    ds = [d for d, _, mode in by_target.get(cnc_key, []) if mode == "full" and d]
    return min(ds) if ds else None


def never_co_in_force(a_cnc, a_date, b_cnc, b_date, by_target):
    """True when the OLDER act was fully repealed (incl. notamment / remplace, either edition) on or before the newer
    act's date -> the two texts never applied together, so they cannot contradict (lex posterior already executed)."""
    if not (a_date and b_date):
        return False
    (o, od), (n, nd) = sorted([(a_cnc, a_date), (b_cnc, b_date)], key=lambda x: x[1])
    rd = full_repeal_date(o, by_target)
    return bool(rd and rd <= nd)


def repealed_now(cnc_key, by_target):
    return full_repeal_date(cnc_key, by_target) is not None


TYPE_FR = r"(lois?|ordonnances?|d[ée]crets?|arr[êe]t[ée]s?|d[ée]cisions?)"
TYPE_AR = r"(القانون|قانون|القانون النظامي|الأمر القانوني|أمر قانوني|الأمر|المرسوم|مرسوم|المقرر|مقرر|القرار)"
AR_CLASS = {"قانون": "loi", "القانون": "loi", "القانون النظامي": "loi", "الأمر القانوني": "ordonnance", "أمر قانوني": "ordonnance",
            "الأمر": "ordonnance", "المرسوم": "décret", "مرسوم": "décret", "المقرر": "arrêté", "مقرر": "arrêté", "القرار": "décision"}
FR_CLASS = {"loi": "loi", "ordonnance": "ordonnance", "decret": "décret", "arrete": "arrêté", "decision": "décision"}
REF_NUM = re.compile(TYPE_FR + r"\s*(?:organiques?\s*)?(?:n\s*[°º]|n°|no\.?|n\s*o)?\s*(\d{1,4})\s*[-–./ ]\s*(\d{1,4})\b", re.I)
REF_NUM_DATE = re.compile(TYPE_FR + r"\s*(?:n\s*[°º]|n°|no\.?)?\s*(\d{1,4})\s+du\s+\d{1,2}\s*(?:er)?\s+[a-zéû]+\s+(\d{4})", re.I)
REF_AR = re.compile(TYPE_AR + r"\s*(?:رقم)?\s*:?\s*(\d{1,4})\s*[-–/.]\s*(\d{1,4})")
MODIFY_FR = re.compile(r"modifi|compl[ée]t|abrog|rempla|rectifi", re.I)
MODIFY_AR = re.compile(r"يعدل|يكمل|يلغي|يحل محل|يتمم|تعديل")
APPLY = re.compile(r"application d|pris pour l.application|d.application de|المطبق|تطبيق", re.I)


def _yn(a, b):
    """('82','171') -> (1982,171); ('2017','019') -> (2017,19); ('019','2017') -> (2017,19)."""
    a, b = a.strip(), b.strip()
    if len(a) == 4 and a[:2] in ("19", "20"):
        return int(a), int(b)
    if len(b) == 4 and b[:2] in ("19", "20"):
        return int(b), int(a)
    if len(a) <= 2:
        y = int(a)
        return (1900 + y if y >= 57 else 2000 + y), int(b)
    return None


def title_refs(title):
    """-> set of edition-free keys 'class:number-year' cited in an act title (FR or AR)."""
    t = dehyphen(title)
    out = set()
    for m in REF_NUM.finditer(t):
        cls = FR_CLASS.get(C.norm(m.group(1)).rstrip("s"))
        yn = _yn(m.group(2), m.group(3))
        if cls and yn:
            out.add(f"{cls}:{yn[1]}-{yn[0]}")
    for m in REF_NUM_DATE.finditer(t):
        cls = FR_CLASS.get(C.norm(m.group(1)).rstrip("s"))
        if cls:
            out.add(f"{cls}:{int(m.group(2))}-{int(m.group(3))}")
    for m in REF_AR.finditer(t.translate(AR_DIG)):
        cls = AR_CLASS.get(m.group(1))
        yn = _yn(m.group(2), m.group(3))
        if cls and yn:
            out.add(f"{cls}:{yn[1]}-{yn[0]}")
    return out


def title_modifies(title, target_cnc):
    t = dehyphen(title)
    return target_cnc in title_refs(t) and bool(MODIFY_FR.search(t) or MODIFY_AR.search(t))


def modified_refs(title):
    """acts the title says it modifies/replaces (NOT merely cites: two application decrees of one law can conflict)."""
    t = dehyphen(title)
    return title_refs(t) if (MODIFY_FR.search(t) or MODIFY_AR.search(t)) and not APPLY.search(t) else set()


def title_applies(title, target_cnc):
    t = dehyphen(title)
    return target_cnc in title_refs(t) and bool(APPLY.search(t))


INDIV_FR = re.compile(
    r"agr[ée]ment d.une|agr[ée]ment de la soci|portant agr[ée]ment|agr[ée]ant|"
    r"(?:approuvant|portant approbation)(?!\s+(?:du|des|le|les)\s+(?:r[èe]glements?|statuts?|codes?|cahiers?))|d[ée]clarant d.utilit[ée]|"
    r"d[ée]claration d.utilit[ée]|lotissement|"
    r"nomination|nommant|titularisation|portant int[ée]gration|portant d[ée]tachement|mise [àa] la retraite|cessation de fonction|"
    r"r[ée]vocation|portant avancement|tableau d.avancement|portant reclassement|bonification|portant promotion|promotion au grade|"
    r"d[ée]mission|portant exon[ée]ration|exon[ée]rant|suspension (?:des|de) droits|portant reconduction|"
    r"jours des audiences|calendrier des audiences|nous,? pr[ée]sident du tribunal|يقضي بتغيير وجهة|رفع حظر التجول|couvre-feu|"
    r"portant concession|concession (?:provisoire|d[ée]finitive)|"
    r"autorisation d.occupation|portant autorisation|autorisant|attribution d.un|portant octroi|prix de vente|fixant (?:les|le) prix|"
    r"fixation (?:des|du) prix|prix maxim|calendrier|vacances scolaires|ann[ée]e scolaire|ouverture d.un|portant ouverture|"
    r"(?:organisation|ouverture) (?:d.un|du|des) concours|concours (?:\w+ ){0,6}(?:session|ann[ée]e|au titre|19\d\d|20\d\d)|"
    r"convocation du coll[èe]ge|convoquant|int[ée]rim|d[ée]l[ée]gation de (?:la )?signature|reconnaissance d.utilit|subvention|"
    r"naturalisation|au profit de (?:la soci|l.entreprise|m\.|monsieur|mme)|au b[ée]n[ée]fice de (?:la soci|m\.|monsieur)|accord[ée]e? [àa] la soci[ée]t[ée]|permis (?:de recherche|d.exploitation)|"
    r"portant attribution|ratifi|portant transfert|affectation|liste des candidats|r[ée]sultats|"
    r"accordant (?:le|un|une|la)|permis de (?:petite )?(?:recherche|exploitation)|cong[ée]s scolaires|enqu[êe]te de commodo", re.I)
INDIV_AR = re.compile(r"تعيين|ترسيم|ترقية|يقضي بترخيص|بترخيص الإستغلال|رخصة|يقضي بمنح|بمنح رخصة|المصادقة على (?!النظام)|"
                      r"تجزئة|استدعاء هيئة الناخبين|إعفاء|الأسعار|أسعار|العطل|مسابقة|تناوب الوزراء|تفويض (?:التوقيع|الإمضاء)|"
                      r"لصالح (?:شركة|الشركة|مؤسسة|السيد)|لفائدة (?:شركة|الشركة|السيد)|"
                      r"اعتماد (?:شركة|مؤسسة|جمعية|تعاونية)|للاعتماد والمصادقة|إحالة .{0,12}التقاعد|المصادقة على اتفاقية")


def is_individual_title(title):
    t = title or ""
    return bool(INDIV_FR.search(t) or INDIV_AR.search(t))


SECTOR_KW = {
    "finances": r"financ|budget|tr[ée]sor|douane|imp[ôo]ts|المالية", "economie": r"[ée]conomi|plan\b|planification|الاقتصاد",
    "justice": r"justice|العدل", "interieur": r"int[ée]rieur|d[ée]centralisation|الداخلية", "defense": r"d[ée]fense|الدفاع",
    "sante": r"sant[ée]|الصحة", "affaires_sociales": r"affaires sociales|action sociale|enfance|famille|الشؤون الاجتماعية",
    "equipement": r"[ée]quipement|travaux publics|construction|التجهيز", "transports": r"transport|النقل",
    "urbanisme": r"habitat|urbanisme|am[ée]nagement du territoire|الإسكان|العمران", "commerce": r"commerce|التجارة",
    "industrie": r"industri|الصناعة", "artisanat": r"artisanat|الصناعة التقليدية", "tourisme": r"tourisme|السياحة",
    "mines": r"mines|g[ée]olog|المعادن", "petrole_energie": r"p[ée]trole|[ée]nergie|hydrocarbur|المحروقات|الطاقة|النفط",
    "hydraulique": r"hydraulique|assainissement|المياه", "peche": r"p[êe]che|maritime|الصيد", "agriculture": r"agricul|d[ée]veloppement rural|الزراعة|التنمية الريفية",
    "elevage": r"[ée]levage|الثروة الحيوانية|التنمية الحيوانية", "education": r"[ée]ducation|enseignement|formation|التعليم|التهذيب",
    "fonction_publique": r"fonction publique|travail|emploi|الوظيفة العمومية|العمل", "affaires_etrangeres": r"affaires [ée]trang[eè]res|coop[ée]ration|الخارجية",
    "communication": r"communication|information|t[ée]l[ée]com|postes|num[ée]rique|الاتصال|الإعلام",
    "culture": r"culture|islamiques|الثقافة|الشؤون الإسلامية", "jeunesse_sports": r"jeunesse|sports|الشباب|الرياضة",
    "environnement": r"environnement|البيئة",
    "president_rep": r"pr[ée]sident de la r[ée]publique|chef de l.[ée]tat|comit[ée] militaire|رئيس الجمهورية",
    "premier_ministre": r"premier ministre|secr[ée]tariat g[ée]n[ée]ral du gouvernement|الوزير الأول",
}
SECTOR_KW = {k: re.compile(v, re.I) for k, v in SECTOR_KW.items()}
EXEC_CLAUSE = re.compile(r"chacun en ce qui le concerne|chacun dans son domaine|charg[ée]s? de l.ex[ée]cution|كل فيما يعنيه|بتنفيذ", re.I)


def authority_sectors(s):
    return {k for k, rx in SECTOR_KW.items() if rx.search(s or "")}


def same_authority(a, b):
    """Both authority strings name at least one common ministry sector (renamed / reordered / paraphrased lists)."""
    sa, sb = authority_sectors(a), authority_sectors(b)
    co = {"finances", "economie"}
    if sa - co and sb - co:
        sa, sb = sa - co, sb - co
    if sa & sb:
        return True
    na = set(C.namekey(a).split()) - {"le", "la", "les", "de", "des", "du", "et", "l", "d"}
    nb = set(C.namekey(b).split()) - {"le", "la", "les", "de", "des", "du", "et", "l", "d"}
    return bool(na and nb) and len(na & nb) / len(na | nb) >= 0.6


def is_execution_authority(s):
    return bool(EXEC_CLAUSE.search(s or ""))


GENERIC_ORGAN = re.compile(
    r"conseill(?:er|ers|lers?)\b|charg[ée]s? de mission|comit[ée] de (?:gestion|direction|suivi)|conseil de (?:discipline|direction|perfectionnement)|"
    r"direct(?:ion|eur) des [ée]tudes|commissaires? aux comptes|secr[ée]taire g[ée]n[ée]ral|service de la (?:chancellerie|traduction|comptabilit)|"
    r"\bservice\b|\bbureau\b|\bposte v[ée]t[ée]rinaire|cabinet|attach[ée]s?|comit[ée] des [ée]tudes|conseil p[ée]dagogique|"
    r"\bcomit[ée]\s*$|organes? de", re.I)
ORG_TITLE = re.compile(r"fixant les attributions|portant (?:cr[ée]ation|r[ée]organisation|organisation)|fixant l.organisation|"
                       r"portant statuts?|r[èe]gles d.organisation|يحدد صلاحيات|إنشاء|تنظيم", re.I)


UNRESOLVED = re.compile(r"(?:\bil|\bqui|\bils)\s*$|journal officiel", re.I)


def institution_unresolved(institution):
    return bool(UNRESOLVED.search((institution or "").strip(" ,;:.")))


TERRITORIAL = re.compile(r"\b(?:wali|hakem|gouverneur|pr[ée]fet|chef de (?:circonscription|subdivision)|commandant de cercle|maire)\b"
                         r"\s*(?:de la |du |de l.|des |de |d.)?(?:wilaya |r[ée]gion |moughataa |commune |district )?(?:de la |du |de l.|des |de |d.)?([A-Za-zÀ-ÿ'’ -]{3,40})", re.I)
SIGN_DELEG = re.compile(r"^a signer|habilite a signer|delegation (?:de|est donnee)")


def different_territory(a, b):
    """two territorial heads (walis/hakems/governors) named for DIFFERENT places: each acts in its own territory."""
    ma, mb = TERRITORIAL.search(a or ""), TERRITORIAL.search(b or "")
    if not (ma and mb):
        return False
    pa, pb = C.namekey(ma.group(1)).split(), C.namekey(mb.group(1)).split()
    pa = [w for w in pa if w not in ("cas", "ou", "president", "des", "du", "de", "la", "le")]
    pb = [w for w in pb if w not in ("cas", "ou", "president", "des", "du", "de", "la", "le")]
    return bool(pa and pb) and not (set(pa) & set(pb))


def is_generic_organ(institution):
    return bool(GENERIC_ORGAN.search(institution or ""))


def is_org_title(title):
    return bool(ORG_TITLE.search(title or ""))


JO_HEADER = re.compile(r"(?:\d{1,4}\s*(?:bis\s*)?)?Journal\s+Officiel\s+de\s+la\s+R[ée]publique\s+Islamique\s+de\s+Mauritanie(?:\s*du)?"
                       r"(?:\s*\d{1,2}(?:\s*er)?(?:\s+[A-Za-zéûÉ]+)?(?:\s+\d{4})?)?(?:\s*[.…,]+\s*\d{1,4}(?:\s*bis)?)?", re.I)
JO_BACKCOVER = re.compile(r"ABONNEMENTS ET ACHATS AU NUM[EÉ]RO.*", re.I | re.S)


TABLE_LEADER = re.compile(r"\.{5,}|…{2,}|\|")


def is_table_fragment(text):
    """budget / effectifs tables OCR'd as 'articles': dot leaders or pipes next to numbers dominate the text."""
    t = text or ""
    leaders = len(TABLE_LEADER.findall(t))
    nums = len(re.findall(r"\d[\d .]{2,}", t))
    return leaders >= 3 and nums >= 3


def strip_jo_noise(text):
    return JO_HEADER.sub(" ", JO_BACKCOVER.sub(" ", text or ""))


def norm_def(s):
    """definition text for comparison: JO noise out, Arabic conjunction prefix and spacing artefacts neutralised."""
    t = strip_jo_noise(s)
    t = re.sub(r"(?<!\S)و(?=\S)", "", t)
    t = re.sub(r"(?<!\S)أو(?=\S)", "أو ", t)
    t = C.norm(t)
    t = re.sub(r"[^\w\s]", " ", t)
    return set(w for w in t.split() if len(w) >= 3)


def body_fingerprint(article_texts):
    h = hashlib.sha1()
    for t in article_texts:
        h.update(re.sub(r"\s+", " ", t or "").strip().encode())
    return h.hexdigest()


def _rel_codes(a, b, ctx):
    """relation traps shared by all detectors (act-level)."""
    meta, by_target, links = ctx["meta"], ctx["by_target"], ctx["links"]
    ma, mb = meta.get(a, {}), meta.get(b, {})
    ca, cb = C.cnc(a), C.cnc(b)
    codes = []
    if never_co_in_force(ca, ma.get("date"), cb, mb.get("date"), by_target):
        codes.append("REPEAL_NEVER_CO_IN_FORCE")
    elif repealed_now(ca, by_target) or repealed_now(cb, by_target):
        codes.append("REPEALED_NOW")
    lk = links.get((ca, cb), set()) | links.get((cb, ca), set())
    ta, tb = ma.get("title") or "", mb.get("title") or ""
    twa, twb = meta.get(ma.get("twin") or "", {}).get("title") or "", meta.get(mb.get("twin") or "", {}).get("title") or ""
    if lk & {"amend", "articles"} or title_modifies(ta + " " + twa, cb) or title_modifies(tb + " " + twb, ca):
        codes.append("AMENDMENT_PAIR")
    if title_applies(ta + " " + twa, cb) or title_applies(tb + " " + twb, ca):
        codes.append("APPLICATION_TEXT")
    for t_ in (ta + " " + twa, tb + " " + twb):
        if APPLY.search(dehyphen(t_)) and any(repealed_now(x, by_target) for x in title_refs(t_)):
            codes.append("PARENT_LAW_REPEALED")
            break
    tgt_a = {t for (s, t) in ctx["links_by_actor"].get(ca, ())} | modified_refs(ta + " " + twa)
    tgt_b = {t for (s, t) in ctx["links_by_actor"].get(cb, ())} | modified_refs(tb + " " + twb)
    if (tgt_a & tgt_b) - {ca, cb}:
        codes.append("AMENDMENT_SIBLINGS")
    fa, fb = ctx["body"].get(a), ctx["body"].get(b)
    if fa and fa == fb:
        codes.append("SAME_BODY_DUPLICATE")
    return codes


def classify_contradiction(rec, ctx):
    """act-level codes + per-channel codes; 'ALL_CHANNELS_FILTERED' when no value channel survives the typed re-check."""
    a, b = rec["a"]["act_id"], rec["b"]["act_id"]
    meta = ctx["meta"]
    codes = _rel_codes(a, b, ctx)
    ta, tb = meta.get(a, {}).get("title"), meta.get(b, {}).get("title")
    if is_individual_title(ta) or is_individual_title(tb):
        codes.append("INDIVIDUAL_MEASURE")
    chans = {d["channel"] for d in rec["diffs"]}
    live = []
    if "amount" in chans:
        sub, ok = amount_codes(rec, ctx)
        codes += sub
        if ok:
            live.append("amount")
    if "authority" in chans:
        d = [x for x in rec["diffs"] if x["channel"] == "authority"][0]
        if same_authority(d["a_value"], d["b_value"]):
            codes.append("AUTHORITY_SAME_BODY")
        elif is_execution_authority(d["a_value"]) or is_execution_authority(d["b_value"]):
            codes.append("AUTHORITY_IS_EXECUTION_CLAUSE")
        else:
            live.append("authority")
    if not live:
        codes.append("ALL_CHANNELS_FILTERED")
    if rec.get("subject_jaccard", 1) < 0.5:
        codes.append("WEAK_TOPIC_OVERLAP")
    return sorted(set(codes))


GENERIC_W = set("delai delais jours jour mois annee annees dans compter partir plus tard moins date suivant suivants avant apres "
                "maximum minimum duree periode compter peut doit sont etre cette celui celle leur leurs dont ainsi toute tout "
                "article present presente decret arrete ordonnance".split())


def _cw(text):
    return {w for w in re.findall(r"[a-z]{4,}", C.norm(re.sub(r"\d", " ", text or ""))) if w not in GENERIC_W}


def object_alignment(items_a, items_b):
    """max number of shared content words between an A item and a B item that carry DIFFERENT same-role durations or
    amounts -- the detector never checked that the differing numbers attach to the same object."""
    best = 0
    for x in items_a:
        tx = typed_durations(x) | {("money_" + r, v) for r, _, v in typed_money(x)}
        if not tx:
            continue
        for y in items_b:
            ty = typed_durations(y) | {("money_" + r, v) for r, _, v in typed_money(y)}
            roles = {r for r, _ in tx} & {r for r, _ in ty}
            if any({v for r2, v in tx if r2 == r} != {v for r2, v in ty if r2 == r} for r in roles):
                best = max(best, len(_cw(x) & _cw(y)))
    return best


def _items(card):
    return [it.get("text", "") for it in (card.get("deadlines") or []) + (card.get("penalties") or []) if isinstance(it, dict)]


def amount_codes(rec, ctx):
    """Re-derive the amount diff with ROLES and UNITS from the full card items (the detector compared bare numbers of
    any role: a 15-day meeting periodicity vs a 3-month deadline, a 7-day convocation vs a 2-year prison term).
    -> (codes, channel_survives)."""
    a, b = rec["a"]["act_id"], rec["b"]["act_id"]
    ia, ib = _items(ctx["card"](a)), _items(ctx["card"](b))
    da, db = ctx["meta"].get(a, {}).get("date"), ctx["meta"].get(b, {}).get("date")
    codes, ok = [], False
    qtypes = {d["qtype"] for d in rec["diffs"] if d["channel"] == "amount"}
    if "delay_days" in qtypes:
        ra, rb = collections.defaultdict(set), collections.defaultdict(set)
        for t in ia:
            for r, v in typed_durations(t): ra[r].add(v)
        for t in ib:
            for r, v in typed_durations(t): rb[r].add(v)
        common = set(ra) & set(rb)
        if not common:
            codes.append("DURATION_ROLE_MISMATCH")
        elif not any((ra[r] - rb[r]) and (rb[r] - ra[r]) for r in common):
            codes.append("DURATION_UNIT_OR_CLOCK_ARTEFACT")
        else:
            ok = True
    if any(q.startswith("money") for q in qtypes):
        ma_, mb_ = set(), set()
        for t in ia: ma_ |= typed_money(t)
        for t in ib: mb_ |= typed_money(t)
        roles = {r for r, _, _ in ma_} & {r for r, _, _ in mb_}
        if not roles:
            codes.append("MONEY_ROLE_MISMATCH")
        eras_a = {currency_era(da, u) for _, u, _ in ma_} - {None}
        eras_b = {currency_era(db, u) for _, u, _ in mb_} - {None}
        cross = bool(eras_a and eras_b and not (eras_a & eras_b)) if (eras_a and eras_b) else money_cross_era(da, db)
        if cross:
            codes.append("CURRENCY_ERA")
        conv_a = {(r, round(to_new_um(v, currency_era(da, u)), 2)) for r, u, v in ma_ if r in roles}
        conv_b = {(r, round(to_new_um(v, currency_era(db, u)), 2)) for r, u, v in mb_ if r in roles}
        if roles:
            if not ((conv_a - conv_b) and (conv_b - conv_a)):
                codes.append("CURRENCY_EQUAL_AFTER_CONVERSION" if cross else "MONEY_SAME_VALUES")
            else:
                ok = True
    if "percent" in qtypes and not ok:
        ok = True
    if ok and object_alignment(ia, ib) < 2:
        codes.append("OBJECT_UNALIGNED")
    return codes, ok


def classify_competence(rec, ctx):
    a, b = rec["a"]["act_id"], rec["b"]["act_id"]
    meta = ctx["meta"]
    codes = _rel_codes(a, b, ctx)
    if rec["flags"].get("one_repeals_other"):
        codes.append("REPEAL_FLAG_IGNORED")
    if rec["flags"].get("standard_clause") or rec["flags"].get("scope_is_internal_mgmt"):
        codes.append("STANDARD_CLAUSE_FLAG")
    ta, tb = meta.get(a, {}).get("title"), meta.get(b, {}).get("title")
    if is_individual_title(ta) or is_individual_title(tb):
        codes.append("INDIVIDUAL_MEASURE")
    ia, ib = rec["a"]["institution"], rec["b"]["institution"]
    if institution_unresolved(ia) or institution_unresolved(ib):
        codes.append("INSTITUTION_UNRESOLVED")
    elif is_generic_organ(ia) or is_generic_organ(ib):
        codes.append("GENERIC_INTERNAL_ORGAN")
    if same_authority(ia, ib):
        codes.append("SAME_INSTITUTION")
    if is_org_title(ta) and is_org_title(tb):
        same_sector = bool(authority_sectors(ia) & authority_sectors(ib)) or bool(authority_sectors(ta) & authority_sectors(tb))
        codes.append("SUCCESSIVE_REORGANISATION" if same_sector else "EACH_BODY_OWN_STATUTE")
    if different_territory(ia, ib):
        codes.append("DIFFERENT_TERRITORY")
    if SIGN_DELEG.search(C.norm(rec["a"]["scope"])) and SIGN_DELEG.search(C.norm(rec["b"]["scope"])):
        codes.append("INDIVIDUAL_MEASURE")
    return sorted(set(codes))


def classify_definition(rec, ctx):
    a, b = rec["a"]["act_id"], rec["b"]["act_id"]
    codes = _rel_codes(a, b, ctx)
    wa, wb = norm_def(rec["a"]["definition"]), norm_def(rec["b"]["definition"])
    contain = len(wa & wb) / min(len(wa), len(wb)) if wa and wb else 0.0
    clipped = any(len(x) >= 280 or JO_HEADER.search(x) for x in (rec["a"]["definition"], rec["b"]["definition"]))
    if C.jaccard(wa, wb) >= 0.9 or (clipped and contain >= 0.9):
        codes.append("DEFINITION_IDENTICAL_AFTER_NOISE")
    ma_, mb_ = money_values(rec["a"]["definition"]), money_values(rec["b"]["definition"])
    ea, eb = currency_era(rec["a"].get("date")), currency_era(rec["b"].get("date"))
    if ma_ and mb_ and ea != eb:
        codes.append("CURRENCY_ERA")
        if any(money_equal_after_conversion(x, ea, y, eb) for x in ma_ for y in mb_):
            codes.append("CURRENCY_EQUAL_AFTER_CONVERSION")
    if JO_HEADER.search(rec["a"]["definition"]) or JO_HEADER.search(rec["b"]["definition"]):
        codes.append("JO_PAGE_HEADER_IN_TEXT")
    if re.match(r"^[؀-ۿ]{1,3}\s", rec["term"]) and len(rec["term"].split()) <= 2:
        codes.append("GARBLED_TERM")
    return sorted(set(codes))


def classify_near_dup(rec, ctx):
    a, b = rec["a"]["act_id"], rec["b"]["act_id"]
    meta = ctx["meta"]
    codes = _rel_codes(a, b, ctx)
    ta, tb = meta.get(a, {}).get("title"), meta.get(b, {}).get("title")
    if is_individual_title(ta) and is_individual_title(tb):
        codes.append("INDIVIDUAL_MEASURE_TEMPLATE")
    if rec["flags"].get("boilerplate_like"):
        codes.append("BOILERPLATE_FLAG")
    if JO_BACKCOVER.search(rec["a"].get("text", "")) or JO_BACKCOVER.search(rec["b"].get("text", "")):
        codes.append("JO_BACKCOVER_TEXT")
    if is_table_fragment(rec["a"].get("text", "")) or is_table_fragment(rec["b"].get("text", "")):
        codes.append("BUDGET_TABLE_FRAGMENT")
    return sorted(set(codes))


HARD = {
    "contradiction": {"REPEAL_NEVER_CO_IN_FORCE", "AMENDMENT_PAIR", "AMENDMENT_SIBLINGS", "SAME_BODY_DUPLICATE",
                      "INDIVIDUAL_MEASURE", "ALL_CHANNELS_FILTERED"},
    "competence": {"REPEAL_NEVER_CO_IN_FORCE", "AMENDMENT_PAIR", "SAME_BODY_DUPLICATE", "REPEAL_FLAG_IGNORED", "STANDARD_CLAUSE_FLAG",
                   "INDIVIDUAL_MEASURE", "GENERIC_INTERNAL_ORGAN", "INSTITUTION_UNRESOLVED", "SAME_INSTITUTION",
                   "SUCCESSIVE_REORGANISATION", "EACH_BODY_OWN_STATUTE", "DIFFERENT_TERRITORY"},
    "definition": {"REPEAL_NEVER_CO_IN_FORCE", "AMENDMENT_PAIR", "SAME_BODY_DUPLICATE", "DEFINITION_IDENTICAL_AFTER_NOISE", "GARBLED_TERM",
                   "AMENDMENT_SIBLINGS", "CURRENCY_EQUAL_AFTER_CONVERSION"},
    "near_dup": {"SAME_BODY_DUPLICATE", "INDIVIDUAL_MEASURE_TEMPLATE", "BOILERPLATE_FLAG", "JO_BACKCOVER_TEXT", "AMENDMENT_PAIR",
                 "BUDGET_TABLE_FRAGMENT"},
}


MOOT = {"REPEALED_NOW", "PARENT_LAW_REPEALED"}


PRIORITY = ["SAME_BODY_DUPLICATE", "REPEAL_NEVER_CO_IN_FORCE", "REPEAL_FLAG_IGNORED", "AMENDMENT_PAIR", "AMENDMENT_SIBLINGS",
            "CURRENCY_EQUAL_AFTER_CONVERSION", "INDIVIDUAL_MEASURE", "INDIVIDUAL_MEASURE_TEMPLATE", "BOILERPLATE_FLAG",
            "JO_BACKCOVER_TEXT", "BUDGET_TABLE_FRAGMENT", "STANDARD_CLAUSE_FLAG", "INSTITUTION_UNRESOLVED", "SAME_INSTITUTION", "SUCCESSIVE_REORGANISATION",
            "EACH_BODY_OWN_STATUTE", "GENERIC_INTERNAL_ORGAN", "DIFFERENT_TERRITORY", "DEFINITION_IDENTICAL_AFTER_NOISE",
            "GARBLED_TERM", "ALL_CHANNELS_FILTERED"]


TRIAGE = {"OBJECT_UNALIGNED"}


def removed(detector, codes, level=1):
    extra = (MOOT if level >= 2 else set()) | (TRIAGE if level >= 3 else set())
    return bool((HARD[detector] | extra) & set(codes))


def load_ctx(body_for=None):
    meta, twin = C.load_work_meta()
    con = C.ro(C.LG)
    rows = con.execute("SELECT kind,act_id,target_class,target_number,target_year,target_article,date,source,target_date "
                       "FROM event WHERE kind!='publication'").fetchall()
    by_target, links = build_event_index(rows, meta)
    links_by_actor = collections.defaultdict(set)
    for (s, t) in links:
        links_by_actor[s].add((s, t))
    body = {}
    if body_for:
        need = set(body_for)
        cur = collections.defaultdict(list)
        for aid, t in con.execute("SELECT act_id,text FROM article ORDER BY act_id, art_no, rowid"):
            if aid in need:
                cur[aid].append(t)
        body = {a: body_fingerprint(ts) for a, ts in cur.items() if ts}
    con.close()
    cards_con = C.ro(C.CARDS)
    cache = {}

    def card(aid):
        if aid not in cache:
            r = cards_con.execute("SELECT json FROM card WHERE act_id=?", (aid,)).fetchone()
            try:
                cache[aid] = json.loads(r[0]) if r and r[0] else {}
            except Exception:
                cache[aid] = {}
        return cache[aid]
    return {"meta": meta, "twin": twin, "by_target": by_target, "links": links, "links_by_actor": links_by_actor,
            "body": body, "card": card}


LABELS = {
    "contradiction": {
        203: "F", 4585: "F", 7342: "F", 2594: "F", 1580: "F", 9149: "F", 10437: "F", 389: "F", 3556: "F", 2645: "F", 7587: "F",
        8578: "F", 9002: "F", 1593: "F", 1853: "F", 5479: "F", 2060: "T", 2339: "F", 2509: "F", 2374: "F", 2332: "F", 2508: "F",
        10072: "T", 2220: "F", 9138: "F",
        1205: "F", 8357: "F", 5438: "F", 8117: "F", 78: "F", 8127: "F", 7693: "F", 8163: "F", 10512: "F", 775: "F", 3781: "F",
        8071: "F", 5625: "F", 99: "F", 3737: "F", 6071: "F", 9458: "F", 5066: "F", 814: "F", 318: "F"},
    "competence": {i: "F" for i in (9, 11, 27, 226, 252, 259, 520, 525, 537, 539, 656, 1025, 1027, 1030, 1036, 1046, 1059, 1063, 1069, 1075)},
    "definition": {i: ("T" if i == 9 else "F") for i in range(17)},
    "near_dup": {i: "F" for i in (7868, 11918, 26227, 26283, 26398, 30939, 36273, 56575, 60578, 90741)},
}
VALIDATION = {"contradiction": {i: ("T" if i == 6221 else "F") for i in (
    338, 384, 936, 1142, 1362, 2956, 5119, 5149, 6221, 6337, 7130, 7417, 8362, 8647, 8693, 9689,
    258, 930, 1252, 1325, 3538, 3710, 5215, 8827)}}
README_CLAIMS = {"contradiction": {1904: "T", 5451: "F", 5598: "F", 6260: "T", 9753: "F"},
                 "competence": {206: "F", 207: "F", 236: "F", 261: "F", 1070: "F", 1071: "F", 217: "F", 1062: "F"},
                 "definition": {0: "F", 1: "F", 2: "F", 13: "F"}}
FILES = {"contradiction": "contradiction-candidates.jsonl", "competence": "competence-candidates.jsonl",
         "definition": "definition-candidates.jsonl", "near_dup": "near-duplicate-candidates.jsonl"}
CLASSIFY = {"contradiction": classify_contradiction, "competence": classify_competence,
            "definition": classify_definition, "near_dup": classify_near_dup}


def _iter(det, wanted=None):
    with open(f"{C.OUT}/{FILES[det]}") as f:
        for i, line in enumerate(f):
            if wanted is None or i in wanted:
                yield i, json.loads(line)


def _unit_tests():
    assert currency_era("1965-02-23") == "CFA" and currency_era("2017-07-18") == "UM_OLD" and currency_era("2019-04-29") == "UM_NEW"
    assert money_equal_after_conversion(4_000_000, "UM_OLD", 400_000, "UM_NEW")
    assert months_key(360) == months_key(365) == ("m", 12)
    assert ("deadline", ("d", 15)) in typed_durations("dans un délai de quinze jours")
    assert not typed_durations("du 22 décembre 2018 à 0 heure au 31 décembre")
    assert not typed_durations("jeudi 18 Septembre 2014 à 14 heures")
    assert ("prison", ("m", 6)) in typed_durations("emprisonnement de six mois à deux ans")
    assert ("sanction", ("m", 6)) in typed_durations("Retrait temporaire du certificat de six (6) mois à deux (2) ans")
    assert ("fine", "ouguiyas", 500000) in typed_money("amende de cinq cent mille (500 000) ouguiyas")
    assert effective_mode("repeals_contrary", "المادة 34- يلغي هذا المرسوم ترتيبات المرسوم رقم85 - 159 بتاريخ 31 يوليو 1985") == "full"
    assert effective_mode("repeals_contrary", "Sont abrogées toutes dispositions antérieures con-\ntraires au présent décret") == "contrary"
    assert ("periodicity", ("d", 15)) in typed_durations("se réunit une fois tous les quinze jours")
    assert effective_mode("repeals_contrary", "Sont abrogées toutes dispositions antérieures contraires à la présente loi, notamment les dispositions de la loi n°2017 – 019 du 18 juillet 2017") == "full"
    assert effective_mode("repeals_contrary", "notamment l’article 20 de la loi n° 2015-031") == "articles"
    assert effective_mode("amends", "La présente loi abroge toutes les dispositions antérieures qui lui sont contraires et remplace la loi n° 2016-014 du 15 avril 2016") == "full"
    assert effective_mode("amends", "L'article 4 du même décret est abrogé et remplacé par les dispositions suivantes") == "amend"
    assert "ordonnance:3-1978" in title_refs("modifiant l'ordonnance n° 3 du 14 septembre 1978, portant institution d'une Cour spéciale")
    assert "décret:24-2005" in title_refs("abrogeant et remplaçant certaines dispositions du décret 024-2005 du 14 mars 2005")
    assert "loi:27-2012" in title_refs("يعدل بعض أحكام القانون النظامي رقم 027-2012 الصادر بتاريخ 12 أبريل 2012")
    assert "loi:24-2009" in title_refs("portant application de la loi n° 2009.024 du 07 avril 2009")
    assert same_authority("Ministre de l'Économie et des Finances", "Ministre des Finances")
    assert not same_authority("Président de la République (décrets fixant les journées fériées)", "Premier ministre (décrets prévus à l'article 3)")
    assert fr_words_to_int("quatre millions") == 4_000_000 and fr_words_to_int("quatre cent mille") == 400_000
    assert 4_000_000 in money_values("les litiges dont la valeur pécuniaire n’excède pas quatre millions d’ouguiyas.")
    assert 400_000 in money_values("n’excède pas quatre cent mille (400.000)ouguiyas.")
    assert different_territory("Wali du Hodh Charghi", "Wali du Trarza")
    assert norm_def("كل عمل يهدف بشكل مباشر أوغير مباشر") == norm_def("كل عمل يهدف بشكل مباشر أو غير مباشر")
    assert "journal" not in strip_jo_noise("de cette position par 1638 Bis Journal Officiel de la République Islamique de Mauritanie 30 No").lower()
    assert is_individual_title("approuvant et déclarant d'utilité publique les plans de lotissement de la zone au nord des Ambassades")
    assert strip_jo_noise("position par 1638 Bis Journal Officiel de la République Islamique de Mauritanie 30 Novembre 2018 ...... 1438 rapport").split() == ["position", "par", "rapport"]
    print("unit tests: OK")


def evaluate(name, labels, ctx):
    tot_before = tp_before = 0
    kept_lv = collections.Counter(); tp_lv = collections.Counter()
    for det, lab in labels.items():
        recs = dict(_iter(det, set(lab)))
        n = len(lab); t = sum(1 for v in lab.values() if v == "T")
        kept = {1: [], 2: [], 3: []}; lost_true = []; fam = collections.Counter()
        for i, r in recs.items():
            codes = CLASSIFY[det](r, ctx)
            fam.update(codes)
            if removed(det, codes) and lab[i] == "T":
                lost_true.append((i, codes))
            for lv in (1, 2, 3):
                if not removed(det, codes, level=lv):
                    kept[lv].append(i)
        msg = []
        for lv in (1, 2, 3):
            tk = sum(1 for i in kept[lv] if lab[i] == "T")
            kept_lv[lv] += len(kept[lv]); tp_lv[lv] += tk
            msg.append(f"L{lv} {tk}/{len(kept[lv])}")
        print(f"[{name}:{det}] n={n} true={t} ({t/n:.0%}) | " + " | ".join(msg) + f" | true removed by L1: {lost_true}")
        print("   trap codes:", dict(fam.most_common()))
        tot_before += n; tp_before += t
    print(f"[{name}:ALL] before {tp_before}/{tot_before} | " + " | ".join(f"L{lv} {tp_lv[lv]}/{kept_lv[lv]}" for lv in (1, 2, 3)))


def main(full=False):
    _unit_tests()
    acts = set()
    for group in (LABELS, VALIDATION, README_CLAIMS):
        for det, lab in group.items():
            for _, r in _iter(det, set(lab)):
                acts |= {r["a"]["act_id"], r["b"]["act_id"]}
    ctx = load_ctx(body_for=None if full else acts)
    if full:
        ctx["body"] = full_bodies()
    evaluate("sample", LABELS, ctx)
    evaluate("validation", VALIDATION, ctx)
    evaluate("readme-claims", README_CLAIMS, ctx)
    if full:
        full_counts(ctx)


def full_bodies():
    """act_id -> fingerprint of its article texts, for every act (SAME_BODY_DUPLICATE over the full files)."""
    con = C.ro(C.LG)
    cur = collections.defaultdict(list)
    for aid, t in con.execute("SELECT act_id,text FROM article ORDER BY act_id, art_no, rowid"):
        cur[aid].append(t)
    con.close()
    return {a: body_fingerprint(ts) for a, ts in cur.items() if ts}


def full_counts(ctx):
    for det in ("definition", "competence", "contradiction", "near_dup"):
        acts = set()
        if det != "near_dup":
            for _, r in _iter(det):
                acts |= {r["a"]["act_id"], r["b"]["act_id"]}
        fam = collections.Counter(); rem = 0; rem2 = 0; rem3 = 0; n = 0; survivors = []
        rem_by = collections.Counter(); uniq = collections.Counter()
        sub = {"contradiction": collections.Counter()}
        for i, r in _iter(det):
            n += 1
            codes = CLASSIFY[det](r, ctx)
            for c in codes:
                fam[c] += 1
            if removed(det, codes):
                rem += 1
                for c in [c for c in PRIORITY if c in codes and c in HARD[det]][:1]:
                    rem_by[c] += 1
                only = HARD[det] & set(codes)
                if len(only) == 1:
                    uniq[next(iter(only))] += 1
            if removed(det, codes, level=2):
                rem2 += 1
            if removed(det, codes, level=3):
                rem3 += 1
            elif det in ("contradiction", "competence", "definition"):
                survivors.append(i)
            if det == "contradiction":
                chans = "+".join(sorted({d["channel"] for d in r["diffs"]}))
                sub["contradiction"][(chans, removed(det, codes))] += 1
        print(f"[FULL {det}] n={n} L1 removed={rem} kept={n-rem} | L2 (+moot) kept={n-rem2} | L3 (+triage) kept={n-rem3}")
        if det != "near_dup":
            print("   L3 survivors (first 40):", survivors[:40])
        print("   any-code counts:", dict(fam.most_common()))
        print("   primary removal reason (priority order):", dict(rem_by.most_common()))
        print("   removed by ONE rule only:", dict(uniq.most_common()))
        if det == "contradiction":
            print("   by channel (channel, removed):", dict(sub["contradiction"]))


if __name__ == "__main__":
    main(full="--full" in sys.argv)
