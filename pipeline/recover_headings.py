"""Fill missing act numbers/titles on the structured IGE act cards by walking back through the same Gazette issue to the nearest
act heading before the IGE sentence. Free (local text only). Marks every recovered field and its source page.
Sources of page text, best first: GPT-6.2 Sol reading, PDF text layer (pdf_native / pdf_native_ar), Tesseract.
Usage: python -I recover_headings.py
"""
import collections, glob, json, os, re, sqlite3
HERE = os.path.dirname(os.path.abspath(__file__))
E = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique")
CARDS = os.path.join(E, "06-base-assistant", "ige-acts-structured.json")
H_FR = re.compile(r"((?:Loi(?:\s+organique)?|Ordonnance|D[ée]cret|Arr[êe]t[ée](?:\s+conjoint)?|D[ée]cision)\s+n\s*[°º]?\s*[\w./–-]*\d[\w./–-]*"
                  r"(?:\s+(?:du|en date du)\s+\d{1,2}\s*(?:er|ᵉʳ)?\s+\w+\s+\d{4})?[^\n]{0,180})", re.I)
H_AR = re.compile(r"((?:قانون(?:\s+نظامي)?|أمر\s+قانوني|مرسوم|مقرر(?:\s+مشترك)?|قرار)\s+رقم\s*:?\s*[\d/.\-–\s]{3,14}[^\n]{0,180})")
LF = re.compile(r"(loi\s+de\s+finances|قانون\s+المالية)", re.I)


def page_texts():
    T = collections.defaultdict(dict)
    db = sqlite3.connect(f"file:{os.path.join(E, '05-recherche-ocr', 'data', 'index.sqlite')}?mode=ro", uri=True)
    rank = {"pdf_native": 1, "pdf_native_ar": 2, "tesseract5_fra": 3, "tesseract5_ara": 3, "pdf_old_ocr": 4}
    best = {}
    for fn, p, eng, raw in db.execute("select file, page, engine, raw from page"):
        r = rank.get(eng, 9)
        if (fn, p) not in best or r < best[(fn, p)]:
            best[(fn, p)] = r; T[fn][p] = raw.replace(" ⏎ ", "\n")
    for v in ("prio", "whole", "prod"):
        for f in glob.glob(os.path.join(HERE, "runs", v, "gpt-6.2-sol", "*.json")):
            r = json.load(open(f)); pg = r["page"]; fn = os.path.basename(pg["path"])
            if best.get((fn, pg["page"]), 9) > 2:
                T[fn][pg["page"]] = re.sub(r"<[^>]+>", " ", "".join(b.get("text", "") for b in r["response"]["output"]["message"]["content"]))
    return T


def usable(n):
    return bool(n) and str(n).strip().lower() not in ("none", "null") and any(ch.isdigit() for ch in str(n))


T = page_texts()
cards = json.load(open(CARDS)); fixed = 0
for a in cards:
    if usable(a.get("act_number")):
        continue
    fn = a["issue_file"]; pages = sorted(p for p in (a.get("pages") or []) if isinstance(p, int))
    if not pages or fn not in T:
        continue
    H = H_AR if fn.endswith("-ar.pdf") else H_FR
    quote = ((a.get("ige_articles") or [{}])[0].get("text") or "")[:40]
    found = None
    for p in range(pages[0], 0, -1):
        t = T[fn].get(p, "")
        if p == pages[0] and quote:
            i = t.find(quote[:25]); t = t[:i] if i > 0 else t
        if a.get("ige_role") == "budget":
            ms = [m for m in H.finditer(t) if LF.search(m.group(1))]
        else:
            ms = list(H.finditer(t))
        if ms:
            found = (p, re.sub(r"\s+", " ", ms[-1].group(1)).strip()); break
    if found:
        a["act_heading_recovered"] = {"text": found[1][:240], "page": found[0], "status": "recovered automatically from the issue text, to verify"}
        h = re.sub(r"(\d)\s*([-–/])\s*(\d)", r"\1\2\3", found[1])
        m = re.search(r"n\s*[°º]?\s*([\w./–-]*\d[\w./–-]*)", h) or re.search(r"رقم\s*:?\s*([\d/.\-–\s]{3,14})", h)
        if m:
            a["act_number"] = m.group(1).strip() + " (recovered)"
        fixed += 1
json.dump(cards, open(CARDS, "w"), ensure_ascii=False, indent=1)
print(f"{fixed} cards got a recovered heading")
for a in cards:
    if "act_heading_recovered" in a and a["issue_file"] in ("mauritanie-jo-2021-1485.pdf", "mauritanie-jo-2007-1137.pdf", "mauritanie-jo-2013-1280-bis.pdf"):
        print(" ", a["issue_file"], "->", a["act_heading_recovered"]["text"][:160], "(p.%s)" % a["act_heading_recovered"]["page"])
