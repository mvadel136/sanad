"""HyPE index (plan B2b, 25 Nov): the everyday questions of the knowledge cards (general texts only), encoded with BGE-M3 on Kaggle
(kernel sanad-encode-questions), each linked to the article its card says answers it. Search can then match a typed question to
these questions by meaning (Hypothetical Prompt Embeddings, question-to-question matching) and return their articles.
Output: 08-journal-officiel-texte/vectors-bge-m3/cardq/{cardq.f16.npy, rids.json} (only questions whose article was found).
Usage: python3 build_hype_index.py
"""
import json, os, re, sqlite3
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
ORD = {"premier": 1, "1er": 1, "الأولى": 1, "الاولى": 1, "الأول": 1, "الاول": 1, "الثانية": 2, "الثاني": 2, "الثالثة": 3, "الثالث": 3,
       "الرابعة": 4, "الرابع": 4, "الخامسة": 5, "الخامس": 5, "السادسة": 6, "السادس": 6, "السابعة": 7, "السابع": 7, "الثامنة": 8, "الثامن": 8,
       "التاسعة": 9, "التاسع": 9, "العاشرة": 10, "العاشر": 10}


def art_no(label):
    t = (label or "").translate(DIG).lower()
    m = re.search(r"\d{1,3}", t)
    if m:
        return int(m.group(0))
    for w, n in ORD.items():
        if w in t:
            return n
    return None


def main():
    L = sqlite3.connect(f"file:{D}/legal_graph.sqlite?mode=ro", uri=True)
    rows = [json.loads(l) for l in open(os.path.join(HERE, "kaggle", "ds-q", "cardq.jsonl"))]
    V = np.load(os.path.join(HERE, "kaggle", "out-q", "q", "cardq.f16.npy"))
    assert len(rows) == len(V)
    keep, rids = [], []
    for i, r in enumerate(rows):
        n = art_no(r.get("article"))
        if n is None:
            continue
        x = L.execute("select rowid from article where act_id=? and art_no=? order by rowid limit 1", (r["act_id"], n)).fetchone()
        if x:
            keep.append(i); rids.append(x[0])
    out = os.path.join(D, "vectors-bge-m3", "cardq"); os.makedirs(out, exist_ok=True)
    np.save(os.path.join(out, "cardq.f16.npy"), V[keep])
    json.dump({"rids": rids, "source": "cards/sonnet-5.5-final questions, non-individual cards, BGE-M3 fp16 (Kaggle)"}, open(os.path.join(out, "rids.json"), "w"))
    print(f"card questions {len(rows)}; linked to an article {len(keep)} ({100 * len(keep) / len(rows):.0f}%) -> {out}")


if __name__ == "__main__":
    main()
