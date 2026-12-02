"""Offline vectors of the whole Journal officiel (no AWS, no GPU): Model2Vec potion-multilingual-128M (static embeddings distilled
from BGE-M3; ~1,500 passages/s on this PC's CPU). Same passages and order as embed_gazette.py (Cohere), so both indexes share ids.
Output: 08-journal-officiel-texte/vectors-m2v.npy (float16 [n, 256], L2-normalised) + vectors-m2v.meta.json
Usage: uv run -q --with model2vec --with numpy --with boto3 python embed_local.py
Why: Bedrock (Cohere) is gone after 28 Nov 2026; the Dubai demo must search by meaning offline. Quality is measured, not assumed:
eval_retrieval.py compares words / Cohere / Model2Vec / hybrids on the same questions.
"""
import json, os, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from embed_gazette import OUT, passages

MODEL = "minishlab/potion-multilingual-128M"


def main():
    from model2vec import StaticModel
    rows = passages(); t = time.time()
    m = StaticModel.from_pretrained(MODEL)
    V = m.encode([r[8] for r in rows], show_progress_bar=False).astype(np.float32)
    V /= np.linalg.norm(V, axis=1, keepdims=True) + 1e-9
    np.save(os.path.join(OUT, "vectors-m2v.npy"), V.astype(np.float16))
    json.dump({"model": MODEL, "n": len(rows), "dim": int(V.shape[1]), "built": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "order": "same as passages.sqlite / vectors-int8.npy (embed_gazette.passages())"}, open(os.path.join(OUT, "vectors-m2v.meta.json"), "w"), indent=1)
    print(f"{len(rows)} passages -> vectors-m2v.npy {V.shape} in {time.time() - t:.0f} s")


if __name__ == "__main__":
    main()
