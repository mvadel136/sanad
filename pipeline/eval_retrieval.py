"""Measure page retrieval on the whole Journal officiel with retrieval-eval.json (questions with their known page).
Methods (page-level; passage scores aggregated by max per page):
  words    FTS5 BM25 on page text (gazette.sqlite/pages_fts), query words OR-ed (free, offline)
  cohere   Cohere Embed v4 int8 passage vectors (query embedded on Bedrock; needs AWS)
  m2v      Model2Vec potion-multilingual-128M vectors (local, offline, CPU)
  bge      BGE-M3 passage vectors (local), if vectors-bge-m3.npy exists (not built: 0.6 passages/s on this PC = 123 h)
  hybrid-* reciprocal rank fusion (k=60) of words + the dense method(s)
  +rerank  BGE-reranker-v2-m3 (local) re-orders the top 30 pages of the best hybrid
Scores: hit@1, hit@5, hit@20 and MRR@20. "strict" = the exact page; "issue" = any page of the same issue +- 1 page, either
edition (the twin edition often carries the same act). Results by method x style x edition -> results/retrieval-eval.md
Usage: ./sanad-run <env with numpy, boto3, sentence-transformers> python eval_retrieval.py [--methods words,cohere,bge] [--rerank]
"""
import argparse, collections, json, os, re, sqlite3, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
STOP = set("""le la les de des du un une et en au aux a à pour par sur dans est sont quel quelle quels quelles qui que quoi dont où
comment ce cette ces il elle ils elles se sa son ses leur leurs ou ne pas plus y d l qu n s c j m t mauritanie république
في من على إلى الى عن ما ماذا هل التي الذي الذين هي هو هذه هذا ذلك تلك كيف متى أين و أو ثم كان كانت قد لا لم لن""".split())


def issue_key(fn):
    m = re.search(r"jo-+(\d{4})-(\d+(?:-\d+)?(?:-bis)?)", fn); return (m.group(1), m.group(2)) if m else (fn, "")


def words_rank(g, q, n=200):
    toks = [t for t in re.findall(r"\w+", q.lower()) if t not in STOP and len(t) > 1]
    if not toks:
        return []
    fts = " OR ".join(f'"{t}"' for t in toks[:40])
    return [(f, p) for f, p in g.execute("select file, page from pages_fts where pages_fts match ? order by bm25(pages_fts) limit ?", (fts, n))]


def wordsn_rank(n_db, q, n=200):
    import sys; sys.path.insert(0, HERE); from textnorm import tokens
    stop = set(tokens(" ".join(STOP)))
    toks = [t for t in dict.fromkeys(tokens(q)) if t not in stop and len(t) > 1]
    if not toks:
        return []
    fts = " OR ".join(f'"{t}"' for t in toks[:40])
    return [(f, p) for f, p in n_db.execute("select file, page from pages_norm where pages_norm match ? order by bm25(pages_norm) limit ?", (fts, n))]


LEX = None


def wordsn_lex_rank(n_db, q, n=200, only_translations=False):
    """Normalised words + their French<->Arabic translations mined from linked act titles (lexicon-fr-ar.json), all OR-ed."""
    global LEX
    import sys; sys.path.insert(0, HERE); from textnorm import tokens
    if LEX is None:
        L = json.load(open(os.path.join(D, "lexicon-fr-ar.json"))); LEX = {**L["fr2ar"], **L["ar2fr"]}
    stop = set(tokens(" ".join(STOP)))
    toks = [t for t in dict.fromkeys(tokens(q)) if t not in stop and len(t) > 1]
    tr = [a for t in toks for a, d in LEX.get(t, [])[:2] if d >= 0.3]
    allt = list(dict.fromkeys(tr if only_translations else toks + tr))
    if not allt:
        return []
    fts = " OR ".join(f'"{t}"' for t in allt[:60])
    return [(f, p) for f, p in n_db.execute("select file, page from pages_norm where pages_norm match ? order by bm25(pages_norm) limit ?", (fts, n))]


def dense_rank(V, norms, qv, pid, n=200):
    s = np.empty(len(V), dtype=np.float32)
    for i in range(0, len(V), 50000):
        s[i:i + 50000] = V[i:i + 50000].astype(np.float32) @ qv / norms[i:i + 50000]
    top = np.argpartition(-s, 3000)[:3000]; top = top[np.argsort(-s[top])]
    out, seen = [], set()
    for i in top:
        k = pid[i]
        if k not in seen:
            seen.add(k); out.append(k)
            if len(out) >= n:
                break
    return out


def rrf(lists, k=60, w=None):
    sc = collections.defaultdict(float)
    for j, L in enumerate(lists):
        for r, x in enumerate(L):
            sc[x] += (w[j] if w else 1.0) / (k + r)
    return [x for x, _ in sorted(sc.items(), key=lambda z: -z[1])]


TWIN = collections.defaultdict(set)


def load_twins():
    a = sqlite3.connect(f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro", uri=True)
    for ff, fp, af, ap in a.execute("select fr_file, fr_page, ar_file, ar_page from page_twin"):
        TWIN[(ff, fp)].add((af, ap)); TWIN[(af, ap)].add((ff, fp))


def with_twins(ranked):
    out, seen = [], set()
    for x in ranked:
        for y in [x] + sorted(TWIN.get(x, ())):
            if y not in seen:
                seen.add(y); out.append(y)
    return out


def score(ranked, q):
    gold = (q["file"], q["page"]); gi = issue_key(q["file"]); ok = {gold} | TWIN.get(gold, set())
    twin = next((r for r, x in enumerate(ranked[:20]) if x in ok), None)
    strict = next((r for r, x in enumerate(ranked[:20]) if x == gold), None)
    issue = next((r for r, x in enumerate(ranked[:20]) if issue_key(x[0]) == gi and abs(x[1] - q["page"]) <= 1 or x == gold), None)
    f = lambda r: {"h1": r is not None and r < 1, "h5": r is not None and r < 5, "h20": r is not None, "mrr": 0 if r is None else 1 / (r + 1)}
    return {"strict": f(strict), "issue": f(issue), "twin": f(twin)}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--methods", default="words,cohere,bge"); ap.add_argument("--rerank", action="store_true"); ap.add_argument("--cohere-rerank", action="store_true")
    a = ap.parse_args(); methods = a.methods.split(",")
    Q = json.load(open(os.path.join(HERE, "retrieval-eval.json"))); load_twins()
    g = sqlite3.connect(f"file:{os.path.join(D, 'gazette.sqlite')}?mode=ro", uri=True)
    if os.path.exists(os.path.join(D, "passages.sqlite")):
        pc = sqlite3.connect(f"file:{os.path.join(D, 'passages.sqlite')}?mode=ro", uri=True)
        pid = [(f, p) for f, p in pc.execute("select file, page from passage order by id")]
    else:
        import sys; sys.path.insert(0, HERE); from embed_gazette import passages
        pid = [(r[0], r[1]) for r in passages()]
    ranks = collections.defaultdict(dict)
    for q in Q:
        ranks["words"][q["id"]] = words_rank(g, q["q"])
    if os.path.exists(os.path.join(D, "search-norm.sqlite")):
        nd = sqlite3.connect(f"file:{os.path.join(D, 'search-norm.sqlite')}?mode=ro", uri=True)
        for q in Q:
            ranks["wordsn"][q["id"]] = wordsn_rank(nd, q["q"])
            ranks["wordsn+lex"][q["id"]] = wordsn_lex_rank(nd, q["q"])
            ranks["lexonly"][q["id"]] = wordsn_lex_rank(nd, q["q"], only_translations=True)
            ranks["wordsn|lexonly"][q["id"]] = rrf([ranks["wordsn"][q["id"]], ranks["lexonly"][q["id"]]])
    if "cohere" in methods:
        import boto3
        cl = boto3.client("bedrock-runtime", region_name="eu-central-1")
        V = np.load(os.path.join(D, "vectors-int8.npy"), mmap_mode="r"); norms = np.linalg.norm(V.astype(np.float32), axis=1) + 1e-6
        for q in Q:
            r = cl.invoke_model(modelId="eu.cohere.embed-v4:0", contentType="application/json", accept="application/json",
                                body=json.dumps({"texts": [q["q"]], "input_type": "search_query", "embedding_types": ["float"], "output_dimension": 1024}))
            qv = np.array(json.loads(r["body"].read())["embeddings"]["float"][0], dtype=np.float32)
            ranks["cohere"][q["id"]] = dense_rank(V, norms, qv, pid)
        del V
    mp = os.path.join(D, "vectors-m2v.npy")
    if "m2v" in methods and os.path.exists(mp):
        from model2vec import StaticModel
        mm = StaticModel.from_pretrained(json.load(open(os.path.join(D, "vectors-m2v.meta.json")))["model"])
        V = np.load(mp, mmap_mode="r"); norms = np.ones(len(V), dtype=np.float32)
        QV = mm.encode([q["q"] for q in Q]).astype(np.float32); QV /= np.linalg.norm(QV, axis=1, keepdims=True) + 1e-9
        for q, qv in zip(Q, QV):
            ranks["m2v"][q["id"]] = dense_rank(V, norms, qv, pid)
    ep = os.path.join(D, "vectors-acts-e5s.npy"); eq = os.path.join(HERE, "results", "e5-queries.npy")
    if "e5acts" in methods and os.path.exists(ep) and os.path.exists(eq):
        VA = np.load(ep).astype(np.float32); ids = json.load(open(os.path.join(D, "acts-e5s-ids.json")))
        ac = sqlite3.connect(f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro", uri=True)
        apage = {k: (f, p) for k, f, p in ac.execute("select act_id, file, page from act")}
        QV = np.load(eq); qid = json.load(open(os.path.join(HERE, "results", "e5-queries-ids.json")))
        for i, qv in zip(qid, QV):
            sc = VA @ qv; top = np.argsort(-sc)[:400]; out = []
            for j in top:
                pg = apage.get(ids[j])
                if pg and pg not in out:
                    out.append(pg)
            ranks["e5acts"][i] = out[:200]
    bp = os.path.join(D, "vectors-bge-m3.npy")
    if "bge" in methods and os.path.exists(bp):
        from sentence_transformers import SentenceTransformer
        m = SentenceTransformer("BAAI/bge-m3", device="cpu")
        V = np.load(bp, mmap_mode="r"); norms = np.linalg.norm(V.astype(np.float32), axis=1) + 1e-6
        QV = m.encode([q["q"] for q in Q], batch_size=16, normalize_embeddings=True)
        for q, qv in zip(Q, QV):
            ranks["bge"][q["id"]] = dense_rank(V, norms, qv.astype(np.float32), pid)
    dense = [m_ for m_ in ("cohere", "m2v", "e5acts", "bge") if ranks.get(m_)]
    W = "wordsn" if ranks.get("wordsn") else "words"
    for q in Q:
        ranks[W + "+twins"][q["id"]] = with_twins(ranks[W][q["id"]])
    for m_ in dense:
        for q in Q:
            ranks[f"hybrid-{W}+{m_}"][q["id"]] = rrf([ranks[W][q["id"]], ranks[m_][q["id"]]])
    if ranks.get("cohere") and ranks.get("lexonly"):
        for q in Q:
            i = q["id"]
            ranks["rrf(wordsn,cohere x2)"][i] = rrf([ranks["wordsn"][i], ranks["cohere"][i]], w=[1, 2])
            ranks["rrf(wordsn,cohere,lexonly)"][i] = rrf([ranks["wordsn"][i], ranks["cohere"][i], ranks["lexonly"][i]])
            ranks["rrf(wordsn,cohere x2,lexonly x0.5)"][i] = rrf([ranks["wordsn"][i], ranks["cohere"][i], ranks["lexonly"][i]], w=[1, 2, 0.5])
    if ranks.get("e5acts") and ranks.get("lexonly"):
        for q in Q:
            i = q["id"]; ranks["OFFLINE rrf(wordsn,e5acts,lexonly)"][i] = rrf([ranks["wordsn"][i], ranks["e5acts"][i], ranks["lexonly"][i]])
    if a.cohere_rerank and ranks.get("rrf(wordsn,cohere,lexonly)"):
        import boto3
        cl = boto3.client("bedrock-runtime", region_name="eu-central-1")
        base = "rrf(wordsn,cohere,lexonly)"
        txt = lambda f, p: ((g.execute("select text from page where file=? and page=?", (f, p)).fetchone() or [""])[0] or "")[:2500]
        for q in Q:
            top = ranks[base][q["id"]][:30]
            if not top:
                ranks[base + "+cohere-rerank"][q["id"]] = []; continue
            r = cl.invoke_model(modelId="cohere.rerank-v3-5:0", body=json.dumps({"query": q["q"], "documents": [txt(f, p) or "-" for f, p in top],
                                                                                 "top_n": len(top), "api_version": 2}))
            order = [x["index"] for x in json.loads(r["body"].read())["results"]]
            ranks[base + "+cohere-rerank"][q["id"]] = [top[i] for i in order] + ranks[base][q["id"]][30:]
        with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "retrieval-eval", "model": "cohere-rerank-3.5",
                                "page": f"{len(Q)} queries", "in": 0, "out": 0, "cost_usd": round(len(Q) * 0.002, 4), "latency_s": 0, "stop": "ok"}) + "\n")
    if len(dense) >= 2:
        for q in Q:
            ranks["hybrid-all"][q["id"]] = rrf([ranks[W][q["id"]]] + [ranks[m_][q["id"]] for m_ in dense])
    if a.rerank:
        from sentence_transformers import CrossEncoder
        ce = CrossEncoder("BAAI/bge-reranker-v2-m3", device="cpu", max_length=512)
        base = "hybrid-all" if "hybrid-all" in ranks else (f"hybrid-{W}+{dense[0]}" if dense else W)
        txt = lambda f, p: (g.execute("select text from page where file=? and page=?", (f, p)).fetchone() or [""])[0][:1800]
        for q in Q:
            top = ranks[base][q["id"]][:30]
            s = ce.predict([(q["q"], txt(f, p)) for f, p in top], batch_size=8) if top else []
            ranks[base + "+rerank"][q["id"]] = [x for _, x in sorted(zip(s, top), key=lambda z: -z[0])] + ranks[base][q["id"]][30:]
    rows = []
    for meth, R in ranks.items():
        for grp_name, grp in [("all", lambda q: True), ("style=precise", lambda q: q["style"] == "precise"),
                              ("style=descriptive", lambda q: q["style"] == "descriptive"), ("style=cross", lambda q: q["style"] == "cross"),
                              ("edition=fr", lambda q: q["edition"] == "fr"), ("edition=ar", lambda q: q["edition"] == "ar")]:
            S = [score(R[q["id"]], q) for q in Q if grp(q) and q["id"] in R]
            if S:
                avg = lambda k, m: sum(s[k][m] for s in S) / len(S)
                rows.append((meth, grp_name, len(S), avg("strict", "h1"), avg("strict", "h5"), avg("strict", "h20"), avg("strict", "mrr"),
                             avg("issue", "h5"), avg("issue", "h20"), avg("twin", "h5"), avg("twin", "h20")))
    with open(os.path.join(HERE, "results", "retrieval-eval.md"), "w") as f:
        f.write(f"# Retrieval on the whole Journal officiel ({len(Q)} questions, {time.strftime('%Y-%m-%d %H:%M')})\n\n"
                "| method | group | n | page hit@1 | page hit@5 | page hit@20 | page MRR@20 | issue hit@5 | issue hit@20 | page-or-twin hit@5 | page-or-twin hit@20 |\n|---|---|---|---|---|---|---|---|---|---|---|\n")
        for r in rows:
            f.write(f"| {r[0]} | {r[1]} | {r[2]} | " + " | ".join(f"{x:.1%}" if i < 3 or i > 3 else f"{x:.3f}" for i, x in enumerate(r[3:])) + " |\n")
    for r in rows:
        if r[1] == "all" or r[0].startswith("hybrid"):
            print(f"{r[0]:28} {r[1]:18} n={r[2]:3} h@1 {r[3]:.1%} h@5 {r[4]:.1%} h@20 {r[5]:.1%} mrr {r[6]:.3f} | issue h@20 {r[8]:.1%} | twin h@5 {r[9]:.1%} h@20 {r[10]:.1%}")


if __name__ == "__main__":
    main()
