"""ONE currency rule for every Sanad component that talks about amounts (KNOWN-TRAPS T1; expert-review-2026-11-30/french-numbers-money.md §2;
DF2 F5, 30 Nov 2026). Used by: legal_agent (prompt note + verify), chat (notes under an answer), ca_filters (cross-article detectors),
app.py card_of (card currency notes), exercise/engine.py (agents' standing rule 14), exercise/adviser.py (number check). Free, no model.
Facts (Journal officiel, verified in the corpus; T1):
  - before the ouguiya: CFA francs; loi n° 73-135 du 18 juin 1973, "1 ouguiya pour 5 francs C.F.A." (ouguiya in circulation 29 Jun 1973);
  - décret n° 2017-553 du 27 décembre 2017: art. 7 "1 Ouguiya nouvelle égale à 10 Ouguiya ancienne" from 1 Jan 2018; art. 4 sigles A-UM (old)
    / N-UM (new) from 1 Jan to 30 Jun 2018; art. 5 prices shown in both until 31 Dec 2020;
  - 1 Jan-30 Jun 2018 an amount printed "ouguiya/UM" WITHOUT A-UM / N-UM is ambiguous (loi 2018-017: FR old figures, AR «أوقية جديدة»);
  - "francs" after 1973 are a foreign currency (a neighbour's CFA franc, French francs), never ÷ 50; "jours francs" / "délai franc" is a time
    rule, not money; an ouguiya amount in an act dated before 1973 means the act's date is misread.
Conversion to NEW ouguiya (MRU): CFA ÷ 50 (÷ 5 to old UM, then ÷ 10); old UM ÷ 10.
"""
import re

OUGUIYA_START = "1973-06-29"
CFA_GRACE_END = "1973-10-01"
NEW_UM_START = "2018-01-01"
LABEL_END = "2018-06-30"
DUAL_END = "2020-12-31"
NEW = re.compile(r"\bN\s?-\s?UM\b|\bMRU\b|ouguiyas?\s+nouvelles?|nouvelles?\s+ouguiyas?|أوقية\s+جديدة|أوقيات\s+جديدة|الأوقية\s+الجديدة", re.I)
OLD = re.compile(r"\bA\s?-\s?UM\b|\bMRO\b|ouguiyas?\s+anciennes?|anciennes?\s+ouguiyas?|أوقية\s+قديمة|الأوقية\s+القديمة", re.I)
FOREIGN = re.compile(r"francs?\s+(?:fran[cç]ais|suisses?|belges?)|\bFF\b|\beuros?\b|€|\bdollars?\b|\$|\bUSD\b|\bEUR\b|\bDTS\b|droits de tirage|"
                     r"unit[ée]s? de compte|dirhams?|dinars?|riyals?|يورو|دولار|درهم|دينار", re.I)
CFA = re.compile(r"\bF\.?\s?CFA\b|\bFCFA\b|francs?\s+C\.?F\.?A|(?<!jours\s)(?<!jour\s)(?<!délais\s)(?<!délai\s)(?<!delais\s)(?<!delai\s)\bfrancs?\b(?!\s+(?:et\s+)?(?:ouvrables|calendaires))|فرنك", re.I)
OUG = re.compile(r"ouguiy|\bU\.?\s?M\b|أوقي|اوقي", re.I)
MONEY = re.compile(r"ouguiy|\bU\.?\s?M\b|\bMRU\b|\bMRO\b|\bN\s?-\s?UM\b|\bA\s?-\s?UM\b|أوقي|اوقي|" + CFA.pattern, re.I)


def era(act_date, unit_text=""):
    """(era, certain). era: CFA | UM_OLD | UM_NEW | UM_AMBIGUOUS | FOREIGN | None.
    The printed unit wins (unit_text = the ~40 characters around the amount); then the act's SIGNATURE date."""
    u = unit_text or ""
    if FOREIGN.search(u):
        return "FOREIGN", True
    if NEW.search(u):
        return "UM_NEW", True
    if OLD.search(u):
        return "UM_OLD", True
    if CFA.search(u):
        return ("CFA", True) if (act_date or "9") < CFA_GRACE_END else ("FOREIGN", False)
    if OUG.search(u) and act_date and act_date < OUGUIYA_START:
        return "UM_OLD", False
    if not act_date:
        return None, False
    if act_date < OUGUIYA_START:
        return "CFA", False
    if act_date < NEW_UM_START:
        return "UM_OLD", False
    if act_date <= LABEL_END:
        return "UM_AMBIGUOUS", False
    return "UM_NEW", False


def to_new_um(value, e):
    """Amount in NEW ouguiya (MRU), or None when the era cannot be converted (ambiguous, foreign, unknown)."""
    return {"CFA": value / 50.0, "UM_OLD": value / 10.0, "UM_NEW": float(value)}.get(e)


NOTES = {
    "CFA": {"fr": "Montant en francs CFA (texte antérieur à l'ouguiya, loi n° 73-135 du 18 juin 1973 : 1 UM = 5 FCFA ; 50 FCFA = 1 MRU aujourd'hui).",
            "ar": "مبلغ بالفرنك الإفريقي (نص سابق للأوقية، القانون رقم 73-135 بتاريخ 18 يونيو 1973: أوقية واحدة = 5 فرنكات؛ 50 فرنكا = أوقية جديدة واحدة اليوم).",
            "en": "Amount in CFA francs (text before the ouguiya, loi 73-135 of 18 June 1973: 1 UM = 5 FCFA; 50 FCFA = 1 MRU today)."},
    "UM_OLD": {"fr": "Montant en ouguiyas anciennes (texte antérieur au 1er janvier 2018 ; 10 anciennes = 1 nouvelle, décret n° 2017-553 art. 7).",
               "ar": "مبلغ بالأوقية القديمة (نص سابق لفاتح يناير 2018؛ 10 أوقيات قديمة = أوقية جديدة واحدة، المرسوم رقم 2017-553، المادة 7).",
               "en": "Amount in old ouguiya (text before 1 January 2018; 10 old = 1 new, décret 2017-553 art. 7)."},
    "UM_AMBIGUOUS": {"fr": "Texte du 1er semestre 2018 sans sigle A-UM / N-UM : ouguiya ancienne ou nouvelle, à vérifier (décret n° 2017-553 art. 4).",
                     "ar": "نص من النصف الأول لسنة 2018 دون الرمز A-UM / N-UM: أوقية قديمة أو جديدة، يجب التحقق (المرسوم رقم 2017-553، المادة 4).",
                     "en": "Text of the first half of 2018 without the A-UM / N-UM sign: old or new ouguiya, to be checked (décret 2017-553 art. 4)."},
    "FOREIGN": {"fr": "Montant en monnaie étrangère : ne pas le convertir en ouguiyas.",
                "ar": "مبلغ بعملة أجنبية: لا يحول إلى الأوقية.",
                "en": "Amount in a foreign currency: do not convert it to ouguiya."},
}


def note(e, lang="fr"):
    return (NOTES.get(e) or {}).get(lang) or (NOTES.get(e) or {}).get("fr")


def prompt_rule(lang="fr"):
    """The standing rule for a model prompt (answers: French; agents: English). One text, from the constants above."""
    if lang == "en":
        return ("Amounts and eras (Official Gazette, verified; KNOWN-TRAPS T1): a text signed before 1 January 2018 states amounts in OLD "
                "ouguiya; 1 new ouguiya = 10 old (décret 2017-553, art. 7). From 1 January to 30 June 2018 'A-UM' = old and 'N-UM' = new (art. 4); "
                "an amount of that half-year without either sign is ambiguous: say so. A text before the ouguiya (loi 73-135 of 18 June 1973) states "
                "amounts in CFA francs (1 UM = 5 FCFA, so 50 FCFA = 1 MRU); francs in a later text are a foreign currency, and 'jours francs' is a "
                "time rule, not money. Convert before comparing or applying an amount, and say that you converted.")
    return ("NOTE MONÉTAIRE (Journal officiel, décret n° 2017-553 du 27 décembre 2017, art. 3, 4, 5 et 7 ; loi n° 73-135 du 18 juin 1973) : "
            "« 1 Ouguiya nouvelle égale à 10 Ouguiya ancienne » à partir du 1er janvier 2018 ; du 1er janvier au 30 juin 2018, A-UM = ancienne, "
            "N-UM = nouvelle, et un montant de ce semestre sans sigle est ambigu (dis-le). Un montant d'un texte antérieur à 2018 est en ouguiyas "
            "anciennes (÷ 10 pour l'ouguiya actuelle) ; un texte antérieur à l'ouguiya (juin 1973) est en francs CFA (1 UM = 5 FCFA, soit ÷ 50). "
            "Des « francs » dans un texte postérieur sont une monnaie étrangère ; « jours francs » est un délai, pas un montant. Ne compare "
            "jamais deux montants d'époques différentes sans convertir, et dis que tu as converti.")


def factor10_era_suspect(a, b, act_date):
    """C3/C4: two readings of one amount differing by exactly x10 in a text signed 1 Jul 2017 - 31 Dec 2020 = probably the redenomination
    (one reading in old, one in new ouguiya), not a typo. Pattern 'factor10_currency_2018'."""
    lo, hi = sorted((a, b))
    return lo > 0 and hi == 10 * lo and bool(act_date) and "2017-07-01" <= act_date <= DUAL_END


AMT = re.compile(r"(?<![\d,])\d{1,3}(?:(?:[   ]|\.\s?)\d{3})+(?![\d])")
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def conversions(text):
    """Every exact currency conversion of the amounts (>= 1,000) printed in text: ÷ 10 (old -> new UM), ÷ 5 (CFA -> old UM), ÷ 50 (CFA -> new UM),
    x 10 (new -> old UM). Used by the number checks: a figure that is an exact conversion is 'converted', not 'unsupported'."""
    c = AMT.sub(lambda m: re.sub(r"\D", "", m.group(0)), (text or "").translate(DIG))
    base = {int(x) for x in re.findall(r"\d{4,}", c)}
    return {str(v // k) for v in base for k in (5, 10, 50) if v % k == 0} | {str(v * 10) for v in base}


def amount_eras(text, act_date):
    """Eras of the money amounts in a text (an article, a card): {era: first unit text}. Amount = a number followed (within 25 characters)
    by a currency word."""
    out = {}
    t = (text or "").translate(DIG)
    for m in re.finditer(r"\d[\d .,  ]*\d|\d", t):
        u = re.split(r"\d", t[m.end():m.end() + 30], maxsplit=1)[0]
        if not MONEY.search(u):
            continue
        e, _ = era(act_date, u)
        if e and e not in out:
            out[e] = u.strip()
    return out


UNIT_NEAR = re.compile(r"\s*(?:d[e’']\s*)?(?:UM\b|MRU\b|MRO\b|N\s?-\s?UM|A\s?-\s?UM|ouguiy|F\.?\s?CFA|FCFA|francs?\s+CFA|أوقي|اوقي|فرنك)", re.I)
CUE_NEAR = re.compile(r"soit|÷|divis|convert|équivaut|equivaut|correspond|nouvelles?\b|anciennes?\b|aujourd|actuel|MRU|N-UM|A-UM|"
                      r"\bnew\b|\bold\b|today|أي\s|يعادل|تعادل|جديدة|قديمة|حاليا|اليوم", re.I)


def converted_numbers(answer, numbers, context):
    """The numbers of `numbers` (as written by verify: digits only) that the ANSWER presents as a currency conversion of an amount of the
    context: the value is an exact conversion (÷ 10, ÷ 5, ÷ 50, x 10) of a context amount, a currency unit follows it in the answer, and a
    conversion cue ("soit", "÷", "MRU", "nouvelles", «أي», «جديدة» …) stands within 80 characters before it. Anything else stays unsupported
    (replay on 3,439 stored answers, 30 Nov: without the unit + cue test, 'converted' numbers were mostly act numbers, metres or halves)."""
    conv = conversions(context)
    a = (answer or "").translate(DIG)
    out = []
    for n in numbers:
        if n.lstrip("0") not in conv:
            continue
        rx = re.compile(r"(?<![\d])" + r"[\s.  ]?".join(n) + r"(?![\d])")
        for m in rx.finditer(a):
            tail = a[m.end():m.end() + 60]
            tail2 = re.sub(r"^\s*(?:à|a|au|et|-|–|إلى|الى|و)\s*[\d\s.\u202f\u00a0]+", "", tail)
            if (UNIT_NEAR.match(tail) or UNIT_NEAR.match(tail2)) and CUE_NEAR.search(a[max(0, m.start() - 80):m.end() + 40]):
                out.append(n); break
    return out
