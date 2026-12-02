"""C3 systematic (26 Nov 2026): the same article of the same act, French vs Arabic edition, gives a different amount.
Found by chance on 25 Nov (loi 2018-024 art. 17: FR "250.000 à 5000.000", AR "250.000 إلى 500.000", confirmed on the page images).
Free, no AI, flags only: every candidate must be checked on the page images before it becomes a finding.
Method:
  - pairs = acts with a twin (work.twin_act_id), same type/number/year, edition dates within 3 days or the same issue month;
  - the two editions' article lists must have about the same length (ratio 0.8-1.25), so article N is the same article;
  - in article N of both editions, when both mention a currency (ouguiya / UM / MRO / MRU / أوقية), collect the amounts:
    numbers >= 1,000 written with thousands separators or >= 5 digits; years (1900-2100 without separator) and act numbers
    (NNN-YYYY, YYYY-NNN) are left out;
  - a candidate = the two multisets differ. Strongest: same count of amounts, exactly one value differs (a typo in one edition).
Output: 04-analyse/findings/c3-amount-candidates.jsonl, one line per candidate, strongest first.
"""
import collections, json, os, re, sqlite3
from datetime import date

D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
OUT = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/04-analyse/findings/c3-amount-candidates.jsonl")
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩٬٫", "0123456789,.")
CUR = re.compile(r"ouguiya|\bUM\b|\bMRO\b|\bMRU\b|أوقي|اوقي|أوقيه", re.I)
ACTREF = re.compile(r"\b\d{1,4}\s*[-/–]\s*(?:19|20)\d{2}\b|\b(?:19|20)\d{2}\s*[-/–]\s*\d{1,4}\b")
SEP = "[ .,\u202f\u00a0]"
NUM = re.compile(r"(?<![\d.,])\d{1,4}(?:" + SEP + r"{1,3}\d{3})+(?!\d)|(?<![\d.,])\d{4,}(?!\d)")
NOAMT = re.compile(r"(?:n°|N°|no\.|numéro|رقم|العدد|compte)\s*$", re.I)
ISSUE = re.compile(r"jo-\d{4}-(\d+)")


def amounts(text):
    t = ACTREF.sub(" ", (text or "").translate(DIG))
    t = re.sub(r"(\d)\s*\n\s*(\d)", r"\1\2", t)
    out = []
    for m in NUM.finditer(t):
        s = m.group(0)
        if NOAMT.search(t[max(0, m.start() - 14):m.start()]):
            continue
        v = int(re.sub(r"\D", "", s))
        if re.fullmatch(r"\d{4}", s) and 1900 <= v <= 2100:
            continue
        if v < 1000 or v > 10**12:
            continue
        out.append(v)
    return out


def days(a, b):
    try:
        return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)
    except (TypeError, ValueError):
        return None


def main():
    c = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True)
    arts = collections.defaultdict(dict)
    pages = {}
    for aid, n, p, tx in c.execute("select act_id, art_no, page, text from article where art_no is not null"):
        if n not in arts[aid]:
            arts[aid][n] = tx; pages[(aid, n)] = p
    work = {r[0]: r for r in c.execute("select act_id, edition, type_class, number, number_year, date, title, file, page, twin_act_id from work")}
    pairs = []
    for aid, r in work.items():
        tw = r[9]
        if r[1] != "fr" or not tw or tw not in work:
            continue
        b = work[tw]
        if (r[2], str(r[3]), str(r[4])) != (b[2], str(b[3]), str(b[4])):
            continue
        dd = days(r[5], b[5])
        i1, i2 = ISSUE.search(r[7] or ""), ISSUE.search(b[7] or "")
        if dd is not None and dd > 3 and not (i1 and i2 and i1.group(1) == i2.group(1)):
            continue
        pairs.append((aid, tw))
    stats = collections.Counter(); cands = []
    for fa, aa in pairs:
        A, B = arts.get(fa, {}), arts.get(aa, {})
        if not A or not B:
            stats["no articles in one edition"] += 1; continue
        if not 0.8 <= len(A) / len(B) <= 1.25:
            stats["article counts differ"] += 1; continue
        stats["pairs compared"] += 1
        for n in sorted(set(A) & set(B)):
            if not (CUR.search(A[n]) and CUR.search(B[n])):
                continue
            x, y = amounts(A[n]), amounts(B[n])
            if not x or not y:
                continue
            stats["articles with amounts in both"] += 1
            if collections.Counter(x) == collections.Counter(y):
                stats["same amounts"] += 1; continue
            onlyf = sorted((collections.Counter(x) - collections.Counter(y)).elements())
            onlya = sorted((collections.Counter(y) - collections.Counter(x)).elements())
            if not onlyf and not onlya:
                continue
            strength = 3 if (len(x) == len(y) and len(onlyf) == 1 and len(onlya) == 1) else 2 if len(x) == len(y) else 1
            ratio = (max(onlyf[0], onlya[0]) / min(onlyf[0], onlya[0])) if onlyf and onlya else None
            stats[f"differ (strength {strength})"] += 1
            w = work[fa]
            cands.append({"strength": strength, "pow10": bool(ratio and abs(ratio - round(ratio)) < 1e-9 and str(int(round(ratio))).strip("0") == "1"),
                          "act": f"{w[2]} {w[3]}-{w[4]}", "title": (w[6] or "")[:160], "date_fr": w[5], "date_ar": work[aa][5],
                          "art_no": n, "fr_id": fa, "ar_id": aa, "fr_file": w[7], "fr_page": pages[(fa, n)], "ar_file": work[aa][7],
                          "ar_page": pages[(aa, n)], "fr_amounts": x, "ar_amounts": y, "only_fr": onlyf, "only_ar": onlya,
                          "fr_text": A[n][:900], "ar_text": B[n][:900]})
    cands.sort(key=lambda d: (-d["strength"], -d["pow10"], d["act"]))
    with open(OUT, "w") as f:
        for d in cands:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    print(dict(stats)); print(len(pairs), "pairs;", len(cands), "candidates ->", OUT)


if __name__ == "__main__":
    main()
