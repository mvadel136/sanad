"""C6 (26 Nov 2026; plan step C6): an amount written in words and in digits in the same sentence of the Gazette, and the two disagree.
Seen on the page images during C3: Penal Code art. 295 bis (loi 2011-048, JO 1252) "un million (1.000.000.000) d'ouguiyas"; loi 2025-019
art. 42 (JO 1585-ar) "خمسمائة ألف (50.000) أوقية". One edition contradicts itself: a reader cannot know the amount without another source.
Free, no AI, flags only: every candidate is checked on the page image before it becomes a finding.
Method: in every article (legal_graph.sqlite, both editions), each "<number words> (<digits>)" is read: the words with a small French /
Arabic number-word parser (units, teens, tens, hundreds, mille/ألف, million/مليون, milliard/مليار, "et" / "و"), the digits with any
thousands separators. Candidate = both parse fully and the values differ. Years and decimals are left out.
Output: 04-analyse/findings/c4-words-digits-candidates.jsonl (largest amounts first) and counts.
"""
import collections, json, os, re, sqlite3

D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
OUT = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/04-analyse/findings/c4-words-digits-candidates.jsonl")
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")

FR = {"zéro": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10,
      "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16, "vingt": 20, "vingts": 20, "trente": 30,
      "quarante": 40, "cinquante": 50, "soixante": 60}
FR_MUL = {"cent": 100, "cents": 100, "mille": 1000, "milles": 1000, "mil": 1000, "million": 10**6, "millions": 10**6, "milliard": 10**9, "milliards": 10**9}
AR = {"صفر": 0, "واحد": 1, "واحدة": 1, "أحد": 1, "احد": 1, "إحدى": 1, "اثنان": 2, "اثنين": 2, "اثنتان": 2, "اثنتين": 2, "إثنان": 2, "إثنين": 2,
      "ثلاث": 3, "ثلاثة": 3, "أربع": 4, "أربعة": 4, "اربع": 4, "اربعة": 4, "خمس": 5, "خمسة": 5, "ست": 6, "ستة": 6, "سبع": 7, "سبعة": 7,
      "ثمان": 8, "ثماني": 8, "ثمانية": 8, "تسع": 9, "تسعة": 9, "عشر": 10, "عشرة": 10,
      "عشرون": 20, "عشرين": 20, "ثلاثون": 30, "ثلاثين": 30, "أربعون": 40, "أربعين": 40, "اربعون": 40, "اربعين": 40, "خمسون": 50, "خمسين": 50,
      "ستون": 60, "ستين": 60, "سبعون": 70, "سبعين": 70, "ثمانون": 80, "ثمانين": 80, "تسعون": 90, "تسعين": 90,
      "مائة": 100, "مئة": 100, "مائتان": 200, "مائتي": 200, "مئتان": 200, "مئتي": 200, "مائتا": 200, "مائتين": 200, "مئتين": 200,
      "احدى": 1, "اثني": 2, "اثنا": 2, "إثني": 2, "إثنا": 2, "ثمانمائة": 800,
      "ثلاثمائة": 300, "ثلاثمئة": 300, "أربعمائة": 400, "اربعمائة": 400, "أربعمئة": 400, "خمسمائة": 500, "خمسمئة": 500, "ستمائة": 600, "ستمئة": 600,
      "سبعمائة": 700, "سبعمئة": 700, "ثمانمائة": 800, "ثمانمئة": 800, "ثمانيمائة": 800, "تسعمائة": 900, "تسعمئة": 900}
AR_MUL = {"ألف": 1000, "الف": 1000, "ألفا": 1000, "آلاف": 1000, "الاف": 1000, "ألفان": 2000, "ألفين": 2000, "مليون": 10**6, "مليونا": 10**6,
          "ملايين": 10**6, "مليونان": 2 * 10**6, "مليونين": 2 * 10**6, "مليار": 10**9, "مليارات": 10**9, "مليارا": 10**9}
AR_HUND_SPLIT = {"مائة", "مئة"}


def parse_fr(words):
    total, cur, prev = 0, 0, None
    for w in words:
        if w == "et":
            continue
        if w in FR:
            v = FR[w]
            if w in ("vingt", "vingts") and prev == "quatre":
                cur += 76
            else:
                cur += v
        elif w in ("cent", "cents"):
            cur = (cur or 1) * 100
        elif w in FR_MUL:
            total += (cur or 1) * FR_MUL[w]; cur = 0
        else:
            return None
        prev = w
    return total + cur


def parse_ar(words):
    total, cur = 0, 0
    for w in words:
        if w in ("و",):
            continue
        if w.startswith("و") and len(w) > 2 and (w[1:] in AR or w[1:] in AR_MUL):
            w = w[1:]
        if w in AR_HUND_SPLIT:
            cur = (cur or 1) * 100 if cur < 10 else cur + 100
        elif w in AR:
            cur += AR[w]
        elif w in AR_MUL:
            m = AR_MUL[w]
            if w in ("ألفان", "ألفين", "مليونان", "مليونين"):
                total += m; cur = 0
            else:
                total += (cur or 1) * m; cur = 0
        else:
            return None
    return total + cur


NUMWORD_FR = set(FR) | set(FR_MUL) | {"et"}
NUMWORD_AR = set(AR) | set(AR_MUL) | {"و"}
PAREN = re.compile(r"\(\s*([\d][\d\s.,  ]*\d|\d)\s*\)")


def _ar_tok(t):
    t = re.sub("[\u064B-\u0652\u0640]", "", t)
    if len(t) > 3 and t[0] in "بل" and (t[1:] in AR or t[1:] in AR_MUL):
        t = t[1:]
    return t


def words_before(text, end, ar):
    """The run of number words that ends just before position end (the parenthesis)."""
    left = text[max(0, end - 160):end]
    toks = re.findall(r"[\w؀-ۿ]+", left.lower() if not ar else left)
    if ar:
        toks = [_ar_tok(t) for t in toks]
    run = []
    for t in reversed(toks):
        ok = (t in NUMWORD_AR or (t.startswith("و") and (t[1:] in AR or t[1:] in AR_MUL))) if ar else t in NUMWORD_FR
        if not ok:
            break
        run.append(t)
    run.reverse()
    while run and run[0] in ("et", "و"):
        run = run[1:]
    k = len(toks) - len(run) - 1
    if run and k >= 0 and (toks[k] in ("virgule", "فاصل", "فاصلة") or re.search(r"\d", toks[k])):
        return []
    return run


def digits_value(s):
    s = s.translate(DIG).strip()
    if re.search(r",\d{1,2}$", s) or re.search(r"\.\d{1,2}$", s):
        return None
    d = re.sub(r"\D", "", s)
    return int(d) if d else None


def main():
    c = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True)
    work = {r[0]: r for r in c.execute("select act_id, type_class, number, number_year, date, title, file, text_source from work")}
    stats = collections.Counter(); cands = []
    for rid, aid, n, page, text in c.execute("select rowid, act_id, art_no, page, text from article"):
        ar = aid.startswith("ar:")
        t = re.sub(r"[-‐]\s*\n\s*", "", text or "") if not ar else (text or "")
        t = re.sub(r"\s+", " ", t.translate(DIG))
        for m in PAREN.finditer(t):
            dv = digits_value(m.group(1))
            if dv is None:
                continue
            run = words_before(t, m.start(), ar)
            if not run:
                continue
            after = re.match(r"\s*(\w+)", t[m.end():m.end() + 30])
            if after and (_ar_tok(after.group(1)) in AR_MUL or after.group(1).lower() in FR_MUL):
                continue
            if ar and run == ["مليونا"]:
                continue
            wv = parse_ar(run) if ar else parse_fr(run)
            if wv is None or wv == 0:
                continue
            stats["pairs"] += 1
            if 1900 <= dv <= 2100 and wv == dv:
                continue
            if wv == dv:
                stats["agree"] += 1; continue
            if wv < 100 and dv < 100:
                stats["small differ (not kept)"] += 1; continue
            stats["differ"] += 1
            w = work.get(aid, ("",) * 8)
            cands.append({"act": f"{w[1]} {w[2]}-{w[3]}", "edition": aid[:2], "act_id": aid, "art_no": n, "rowid": rid, "file": w[6], "page": page,
                          "text_source": w[7], "words": " ".join(run), "words_value": wv, "digits": m.group(1), "digits_value": dv,
                          "ratio": round(max(wv, dv) / max(1, min(wv, dv)), 3), "context": t[max(0, m.start() - 160):m.end() + 60]})
    cands.sort(key=lambda d: (-max(d["words_value"], d["digits_value"])))
    with open(OUT, "w") as f:
        for d in cands:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(dict(stats)); print(len(cands), "candidates ->", OUT)


if __name__ == "__main__":
    main()
