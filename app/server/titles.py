"""Act titles as a reader expects them (shared by app.py and build_stats.py)."""
import re

ENACT = re.compile(r"\s*(?:L[’']\s*Assemb|Le\s+Comit[ée]\s+[Mm]ilitaire|Le\s+Pr[ée]sident\s+de\s+la\s+R[ée]publique|Le\s+Premier\s+[Mm]inistre[, ]|"
                   r"Le\s+Conseil\s+des\s+[Mm]inistres|Le\s+Haut\s+Conseil|Le\s+S[ée]nat|ARTICLE\b|Article\s+(?:premier|1er)|ART\.|Vu\s|"
                   r"إن الجمعية|بعد مصادقة|إن رئيس|إن الوزير|المادة\s+(?:الأولى|1)|بناء على)", re.I)
NEW_SENTENCE = re.compile(r"[.;]\s+(?=(?!M\.|Mme|MM\.|S\.A|N°|n°)[A-ZÉÈ][a-zéèêà])")
AR_MONTHS = "يناير|فبراير|مارس|أبريل|ابريل|مايو|ماي|يونيو|يوليو|يوليوز|أغسطس|غشت|أغشت|سبتمبر|شتنبر|أكتوبر|اكتوبر|نوفمبر|نونبر|ديسمبر|دجنبر"
LEAD_DATE = re.compile(r"^\s*(?:\d{1,2}\s+)?(?:" + AR_MONTHS + r")\s+\d{4}\s*[،,]?\s*")


def clean_title(t):
    """Line-break hyphens joined; cut at the enacting formula, the first article or a new sentence; ALL-CAPS to sentence case."""
    if not t:
        return t
    t = re.sub(r"(\w)[-‐]\s+(\w)", r"\1\2", t)
    t2 = LEAD_DATE.sub("", t)
    if len(t2) >= 8:
        t = t2
    m = ENACT.search(t)
    if m and m.start() > 10:
        t = t[:m.start()]
    m = NEW_SENTENCE.search(t, 25)
    if m:
        t = t[:m.start()]
    t = t.strip(" .;:,-–")
    letters = [c for c in t if c.isalpha() and c.isascii() or c in "ÉÈÊÀÂÎÔÛÇéèêàâîôûç"]
    if letters and sum(c.isupper() for c in letters) > 0.8 * len(letters):
        t = t[:1].upper() + t[1:].lower()
    return t
