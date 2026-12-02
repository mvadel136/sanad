"""Detector 4 -- definition inconsistency.
Extract defined terms + their definitions per article (FR: 'on entend par ...', 'au sens du present ..., X designe',
quoted-term 'X designe/s'entend de ...'; AR: 'يقصد بـ...', 'يراد بـ...'); cluster by NORMALIZED TERM across acts; emit
CROSS-ACT pairs where the same term gets DIVERGENT definitions (definition-word Jaccard below a threshold).
Grounding: RESEARCH-CROSS-ARTICLE 'Definition-inconsistency detector' (extract term+definition; group by term; compare
with a hybrid near-dup score to separate trivial wording variance from substantive divergence; jurist confirms).

Deviation noted in README: clustering is by the normalized TERM STRING (exact-term match -> higher precision than
embedding the definition, and no live embedder run -- OCR/RAM constraint). The grounding's BGE-M3 signal is supplied as
the cosine between the two DEFINING ARTICLES from the existing vectors (…/vectors/bge-m3.f16.npy); cross-lingual
same-term clustering (FR<->AR) is left for the judge pilot (needs a term dictionary or definition embeddings).

Run:  ~/venvs/general/bin/python ca4_definition.py
"""
import re, json, collections, time, numpy as np
import ca_common as C

MIN_DEF = 20
DIVERGE_JACC = 0.90
MIN_DEFWORDS = 3
MAXG = 200

Q = "[«»\"“”‘’']"
DEFSTART = r"(?:un|une|le|la|les|l'|des|du|de la|tout|toute|toutes|tous|chaque|le fait|l'ensemble|l'action|celui|celle|cette|ce|toute personne|l'op[ée]ration)"
ON_ENTEND = re.compile(r"on entend par\s*" + Q + r"?\s*(.+?)\s*" + Q + r"?\s*(?:[,:]|(?=\s" + DEFSTART + r"\b))\s*(.+)", re.I | re.S)
QUOTED = re.compile(r"[«“\"]\s*([^»”\".]{2,60}?)\s*[»”\"]\s*(?:,?\s*)(?:d[ée]signe|s'entend de|s'entend)\b\s*(.+)", re.I | re.S)
TERME = re.compile(r"(?:le terme|l'expression|le mot|les termes)\s+" + Q + r"?\s*([^,.;»”\"]{2,50}?)\s*" + Q + r"?\s+(?:d[ée]signe|s'entend de|s'entend)\b\s*(.+)", re.I | re.S)
AR_DEF = re.compile(r"(?:يقصد|يراد)\s*بـ?\s*(.+?)\s*[،,]\s*(.+)", re.S)


def clip_def(s):
    s = re.split(r"(?:\.\s|\n\s*\n|;\s|؛)", s, maxsplit=1)[0]
    return re.sub(r"\s+", " ", s).strip()[:300]


def defwords(d):
    out = set()
    for w in re.findall(r"[A-Za-zÀ-ɏ؀-ۿ]+", d):
        wn = C.norm(w)
        if len(wn) >= 3:
            out.add(wn)
    return out


def extract(text):
    """-> list of (term_norm, term_raw, definition)."""
    out = []
    for rx in (ON_ENTEND, QUOTED, TERME):
        for m in rx.finditer(text):
            term, dfn = m.group(1), clip_def(m.group(2))
            term = re.sub(r"\s+", " ", term).strip(" «»\"'’.,:;")
            tn = C.norm(term)
            if 2 <= len(tn) <= 60 and len(dfn) >= MIN_DEF:
                out.append((tn, term[:70], dfn))
    for m in AR_DEF.finditer(text):
        term = re.sub(r"\s+", " ", m.group(1)).strip()
        dfn = clip_def(m.group(2))
        tn = C.norm(term)
        if 2 <= len(tn) <= 60 and len(dfn) >= MIN_DEF:
            out.append((tn, term[:70], dfn))
    return out


def main():
    t0 = time.time()
    meta, twin = C.load_work_meta()
    status = C.load_act_status()

    vids = json.load(open(C.VIDS))["ids"]
    pos_of = {rid: i for i, rid in enumerate(vids)}
    V = np.load(C.VEC, mmap_mode="r")

    con = C.ro(C.LG)
    defs = []
    for rowid, act_id, text in con.execute("SELECT rowid,act_id,text FROM article WHERE length(text)>=120"):
        for tn, traw, dfn in extract(text):
            dw = defwords(dfn)
            if len(dw) >= MIN_DEFWORDS:
                defs.append((rowid, act_id, tn, traw, dfn, frozenset(dw)))
    con.close()
    print("definition rows extracted:", len(defs), flush=True)

    byterm = collections.defaultdict(list)
    for i, d in enumerate(defs):
        byterm[d[2]].append(i)
    multi = {t: ix for t, ix in byterm.items() if len(ix) >= 2}
    print("distinct terms:", len(byterm), "terms defined in >=2 rows:", len(multi), flush=True)

    def cos(ra, rb):
        pa, pb = pos_of.get(ra), pos_of.get(rb)
        if pa is None or pb is None:
            return None
        a = np.asarray(V[pa], dtype=np.float32); b = np.asarray(V[pb], dtype=np.float32)
        return round(float(a @ b), 4)

    outp = f"{C.OUT}/definition-candidates.jsonl"
    seen = set(); nw = 0; by_term_emitted = collections.Counter()
    with open(outp, "w") as f:
        for term, ix in multi.items():
            if len(ix) > MAXG:
                continue
            for a in range(len(ix)):
                for b in range(a + 1, len(ix)):
                    i, j = ix[a], ix[b]
                    di, dj = defs[i], defs[j]
                    if di[1] == dj[1] or C.is_twin(di[1], dj[1], twin):
                        continue
                    key = (min(di[0], dj[0]), max(di[0], dj[0]), term)
                    if key in seen:
                        continue
                    seen.add(key)
                    jac = C.jaccard(di[5], dj[5])
                    if jac >= DIVERGE_JACC:
                        continue
                    ai, aj = di[1], dj[1]
                    ma, mb = meta.get(ai, {}), meta.get(aj, {})
                    rec = {
                        "detector": "definition_inconsistency", "pair_id": f"{di[0]}__{dj[0]}",
                        "term": term, "term_raw_a": di[3], "term_raw_b": dj[3],
                        "scores": {"definition_jaccard": round(jac, 3), "bge_m3_article_cosine": cos(di[0], dj[0])},
                        "a": {"rowid": di[0], "act_id": ai, "definition": di[4], "type_class": ma.get("type_class"),
                              "date": ma.get("date"), "rank": C.rank_of(ma.get("type_class")),
                              "status": (status.get(ai) or (None,))[0]},
                        "b": {"rowid": dj[0], "act_id": aj, "definition": dj[4], "type_class": mb.get("type_class"),
                              "date": mb.get("date"), "rank": C.rank_of(mb.get("type_class")),
                              "status": (status.get(aj) or (None,))[0]},
                        "flags": {"cross_lingual": ma.get("edition") != mb.get("edition")},
                        "judge_task": "Do these two acts define the SAME term with a MATERIALLY different meaning (substantive inconsistency), or is it only wording variance / a context-specific ('au sens du present texte') definition that is not a real inconsistency? Jurist confirms.",
                    }
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    nw += 1; by_term_emitted[term] += 1
    print(f"WROTE {nw} -> {outp} in {round(time.time()-t0)}s", flush=True)
    print("top terms by candidates:", by_term_emitted.most_common(10), flush=True)


if __name__ == "__main__":
    main()
