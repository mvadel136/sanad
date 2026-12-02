"""F3 check (25 Nov): can the answer pipeline's page search drop the AWS embedding (Cohere Embed v4 on Bedrock) for local BGE-M3?
Same fusion as legal_agent.run (words + translated words + dense, RRF, top 10 pages = what the model reads). Metric on the
answerable questions of the independent test set: evidence page among the 10 pages (strict) and within +-1 page.
Query vectors for BGE-M3 come precomputed from Kaggle (no ONNX load). Cohere costs ~$0.0001 per question (ledger variant embed-eval).
Usage: ./sanad-run uv run -q --with boto3 --with numpy --with snowballstemmer python eval_page_dense.py [--no-cohere]
"""
import json, os, sys, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ["SANAD_DENSE"] = "1"
import article_search as A, legal_agent as LA
rows = [json.loads(l) for l in open(os.path.join(HERE, "kaggle/ds-q/indep.jsonl"))]
V = np.load(os.path.join(HERE, "kaggle/out-exp/q/indep-ft.f16.npy" if A._USE_FT else "kaggle/out-q/q/indep.f16.npy")).astype(np.float32)
A._QV_OVERRIDE.update({r["q"]: V[i] for i, r in enumerate(rows)})
full = {q["id"]: q for q in json.load(open(os.path.join(HERE, "answer-bank", "questions-v3-independent.json")))}
G = LA.Gazette(dense=True)
use_cohere = "--no-cohere" not in sys.argv
res = {m: [0, 0] for m in ("none", "bge", "cohere") if m != "cohere" or use_cohere}; n = 0
for r in rows:
    q = full[r["id"]]
    if q["category"] == "unanswerable" or not q.get("evidence"):
        continue
    n += 1; ev = {(e["file"], e["page"]) for e in q["evidence"]}
    lw, lt = G.words(q["q"]), G.words(q["q"], translate=True)
    for m in res:
        if m == "none":
            ld = []
        elif m == "bge":
            ld = G.dense_bge(q["q"])
        else:
            ld = G.dense(q["q"])
            with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
                f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "embed-eval", "model": "cohere-embed-v4", "page": f"q{r['id']}", "in": 30, "out": 0, "cost_usd": 0.0001}) + "\n")
        pages = LA.rrf([lw, ld, lt])[:10]
        res[m][0] += bool(ev & set(pages)); res[m][1] += any((f, p + d) in set(pages) for f, p in ev for d in (-1, 0, 1))
print(f"{n} answerable questions; evidence page among the 10 pages the model reads:")
for m, (a, b) in res.items():
    print(f"  dense={m:7s} exact page {a}/{n} ({100 * a / n:.1f}%)   page +-1 {b}/{n} ({100 * b / n:.1f}%)")
