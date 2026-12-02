"""Text normalisation for word search in Arabic and French (offline, no model).
Arabic: Unicode NFKC (old PDF presentation forms), remove diacritics and tatweel, unify alef forms (أ إ آ ٱ -> ا), ى -> ي, ة -> ه,
ؤ -> و, ئ -> ي; light stemming in the spirit of Larkey's "light10" (strip one leading conjunction/preposition + article:
وال بال كال فال لل ال و; strip common suffixes: ها ان ات ون ين يه ية ه ة ي) keeping stems of >= 3 letters.
French: lowercase, accents removed, Snowball French stemmer.
Digits: Arabic-Indic -> ASCII. Every token keeps its digits as they are (act numbers matter).
"""
import re, unicodedata

AR_DIAC = re.compile(r"[ً-ٰٟـ]")
AR_PRE = ("وال", "بال", "كال", "فال", "لل", "ال")
AR_SUF = ("ها", "ان", "ات", "ون", "ين", "يه", "يه", "ه", "ي")
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
TOK = re.compile(r"[\w\u0610-\u061A\u064B-\u065F\u0670\u0640\u06D6-\u06ED]+")
_fr = None


def _stem_fr(w):
    global _fr
    if _fr is None:
        import snowballstemmer
        _fr = snowballstemmer.stemmer("french")
    return _fr.stemWord(w)


def norm_ar_word(w):
    w = AR_DIAC.sub("", w)
    w = re.sub("[أإآٱ]", "ا", w).replace("ى", "ي").replace("ة", "ه").replace("ؤ", "و").replace("ئ", "ي")
    if len(w) >= 4 and w[0] == "و":
        w = w[1:]
    for p in AR_PRE:
        if w.startswith(p) and len(w) - len(p) >= 3:
            w = w[len(p):]; break
    for s in AR_SUF:
        if w.endswith(s) and len(w) - len(s) >= 3:
            w = w[:-len(s)]; break
    return w


def tokens(text):
    t = unicodedata.normalize("NFKC", text).translate(DIG).lower()
    out = []
    for w in TOK.findall(re.sub(r"<[^>]+>", " ", t)):
        if re.search(r"[؀-ۿ]", w):
            out.append(norm_ar_word(w))
        elif w.isdigit():
            out.append(w.lstrip("0") or "0")
        else:
            w = "".join(c for c in unicodedata.normalize("NFD", w) if unicodedata.category(c) != "Mn")
            out.append(_stem_fr(w) if len(w) > 3 else w)
    return out


def norm_text(text):
    return " ".join(tokens(text))
