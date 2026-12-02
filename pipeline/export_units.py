"""Export the retrieval units to embed with BGE-M3 (an open model: the same model encodes questions later on any CPU server,
so the vectors stay usable after AWS). Contextual units (research 23 Nov: structure-aware article chunks + a context header):
  - one unit per ARTICLE: "<type> n° <number>-<year> du <date> | <title> | Article <no>" + article text (max 1,800 chars);
  - one unit per PAGE PASSAGE (passages.sqlite, already carry their "[Journal officiel …]" header).
Output: units/articles.jsonl.gz and units/passages.jsonl.gz ({"i": int, "id": str, "t": str}).
Usage: python3 -I export_units.py --lg <legal_graph.sqlite>
"""
import argparse, gzip, json, os, re, sqlite3

D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
HERE = os.path.dirname(os.path.abspath(__file__))
TYPE_AR = {"loi": "قانون", "ordonnance": "أمر قانوني", "décret": "مرسوم", "arrêté": "مقرر", "décision": "قرار", "circulaire": "تعميم"}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--lg", default=os.path.join(D, "legal_graph.sqlite")); a = ap.parse_args()
    out = os.path.join(HERE, "units"); os.makedirs(out, exist_ok=True)
    L = sqlite3.connect(f"file:{a.lg}?mode=ro", uri=True)
    n = 0
    with gzip.open(os.path.join(out, "articles.jsonl.gz"), "wt") as f:
        for rid, aid, no, label, text, ed, tc, num, yr, date, title in L.execute(
                "select a.rowid, a.act_id, a.art_no, a.label, a.text, w.edition, w.type_class, w.number, w.number_year, w.date, w.title "
                "from article a join work w using(act_id) order by a.rowid"):
            t = re.sub(r"\s+", " ", text or "").strip()
            if len(t) < 15:
                continue
            ty = TYPE_AR.get(tc, tc) if ed == "ar" else tc
            head = f"{ty} {num}-{yr}" + (f" ({date})" if date else "") + f" | {re.sub(r'\s+', ' ', title or '')[:220]} | {(label or '').strip() or no}"
            f.write(json.dumps({"i": rid, "id": aid, "t": head + "\n" + t[:1800]}, ensure_ascii=False) + "\n"); n += 1
    P = sqlite3.connect(f"file:{os.path.join(D, 'passages.sqlite')}?mode=ro", uri=True)
    cols = [r[1] for r in P.execute("pragma table_info(passage)")]
    m = 0
    with gzip.open(os.path.join(out, "passages.jsonl.gz"), "wt") as f:
        for rid, fl, pg, part, text in P.execute("select rowid, file, page, part, text from passage order by rowid"):
            t = (text or "").strip()
            if len(t) < 30:
                continue
            f.write(json.dumps({"i": rid, "id": f"{fl}|{pg}|{part}", "t": t[:2400]}, ensure_ascii=False) + "\n"); m += 1
    print(f"articles {n}, passages {m} (passage columns: {cols})")


if __name__ == "__main__":
    main()
