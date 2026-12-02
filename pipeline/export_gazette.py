"""Best text for EVERY Gazette page (88k), with provenance, for search/RAG/archive (phase 7). No AWS call.
Usage: ~/venvs/general/bin/python -I export_gazette.py
Sources, best first: new OCR GPT-6.2 Sol (any run) > French born-digital text layer > Opus 5.5 reading > Arabic born-digital layer
> old OCR (Tesseract) > old OmniPage text. Quality notes: LexMR tier, layer-1 quality flags, layer-2 reader disagreements.
Output folder: ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte/
  pages.tsv.gz      sha256, file, path, page, lang, year, issue, tier, text_source, digits_reliable, quality_flags, text (newlines as \\n escaped)
  gazette.sqlite    table page(...) + FTS5 full-text index pages_fts (unicode61, diacritics removed)
  README.md
"""
import collections, csv, glob, gzip, json, os, re, sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
E = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique")
OUT = os.path.join(E, "08-journal-officiel-texte"); os.makedirs(OUT, exist_ok=True)
RANK = {"gpt-6.2-sol": 1, "pdf_native": 2, "opus-5.5": 3, "pdf_native_ar": 4, "tesseract5_fra": 5, "tesseract5_ara": 5, "pdf_old_ocr": 6}
RELIABLE = {"gpt-6.2-sol", "pdf_native", "opus-5.5"}


def main():
    best, meta = {}, {}
    def offer(k, src, text):
        if k not in best or RANK.get(src, 9) < RANK.get(best[k][0], 9):
            best[k] = (src, text)
    idx = sqlite3.connect(f"file:{os.path.join(E, '05-recherche-ocr', 'data', 'index.sqlite')}?mode=ro", uri=True)
    for sha, p, eng, fn, coll, lang, issue, year, raw in idx.execute("select sha256, page, engine, file, collection, lang, issue, year, raw from page"):
        k = (fn, p); meta.setdefault(k, {"sha256": sha, "collection": coll, "lang": lang, "issue": issue, "year": year})
        offer(k, eng, raw.replace(" ⏎ ", "\n"))
    paths = {}
    for m in ("gpt-6.2-sol", "opus-5.5"):
        for f in glob.glob(os.path.join(HERE, "runs", "*", m, "*.json")):
            if f.split(os.sep)[-3] == "qa" and m == "opus-5.5":
                continue
            r = json.load(open(f)); pg = r["page"]
            if pg.get("image") or r["response"].get("stopReason") != "end_turn":
                continue
            k = (os.path.basename(pg["path"]), pg["page"]); paths[k[0]] = pg["path"]
            meta.setdefault(k, {"sha256": pg.get("sha256", ""), "collection": "", "lang": pg.get("lang", ""), "issue": "", "year": ""})
            offer(k, m, "".join(b.get("text", "") for b in r["response"]["output"]["message"]["content"]))
    W = lambda t: len(re.findall(r"\w", re.sub(r"<[^>]+>", " ", t)))
    replaced = []
    for f in glob.glob(os.path.join(HERE, "runs", "qa", "opus-5.5", "*.json")):
        r = json.load(open(f)); pg = r["page"]
        if r["response"].get("stopReason") != "end_turn":
            continue
        k = (os.path.basename(pg["path"]), pg["page"]); q = "".join(b.get("text", "") for b in r["response"]["output"]["message"]["content"])
        if k in best and best[k][0] == "gpt-6.2-sol" and W(q) > 400 and W(best[k][1]) < 0.7 * W(q):
            best[k] = ("opus-5.5", q); replaced.append(k)
    print("main reader stopped early, second reading published:", replaced)
    tiers = {}
    tp = os.path.join(HERE, "inputs", "lexmr-page-tiers-T3b-T8-2026-11-23.json")
    if os.path.exists(tp):
        for sha, p, tier, lang, path in json.load(open(tp)):
            tiers[(os.path.basename(path), p)] = tier
    flags = collections.defaultdict(list)
    for f in ("QUALITY-FLAGS-L1.tsv", "QUALITY-FLAGS.tsv"):
        fp = os.path.join(HERE, f)
        if os.path.exists(fp):
            for r in csv.DictReader((l for l in open(fp, encoding="utf-8") if not l.startswith("#")), delimiter="\t"):
                fn = r.get("file"); p = int(r.get("page") or 0)
                flags[(fn, p)].append(r.get("flags") or "readers_disagree")
    rows = []
    for k in sorted(best):
        src, text = best[k]; m = meta[k]
        rows.append((m["sha256"], k[0], paths.get(k[0], ""), k[1], m["lang"], str(m["year"]), str(m["issue"]), tiers.get(k, ""), src,
                     int(src in RELIABLE), "+".join(flags.get(k, [])), text))
    with gzip.open(os.path.join(OUT, "pages.tsv.gz"), "wt", encoding="utf-8") as g:
        g.write("sha256\tfile\tpath\tpage\tlang\tyear\tissue\ttier\ttext_source\tdigits_reliable\tquality_flags\ttext\n")
        for r in rows:
            g.write("\t".join(str(x).replace("\\", "\\\\").replace("\t", " ").replace("\n", "\\n") for x in r) + "\n")
    db = os.path.join(OUT, "gazette.sqlite")
    if os.path.exists(db):
        os.replace(db, db + ".prev")
    c = sqlite3.connect(db)
    c.executescript("""create table page(sha256, file, path, page int, lang, year, issue, tier, text_source, digits_reliable int, quality_flags, text);
create virtual table pages_fts using fts5(text, file unindexed, page unindexed, tokenize='unicode61 remove_diacritics 2');""")
    c.executemany("insert into page values (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    c.executemany("insert into pages_fts(text, file, page) values (?,?,?)", [(re.sub(r"<[^>]+>", " ", r[11]), r[1], r[3]) for r in rows])
    c.commit()
    cnt = collections.Counter(r[8] for r in rows)
    print(f"{len(rows)} pages; sources {dict(cnt)}; reliable digits {sum(r[9] for r in rows)}; flagged {sum(1 for r in rows if r[10])}")


if __name__ == "__main__":
    main()
