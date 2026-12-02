"""Plan task 6: OFFLINE dense vectors of the whole Gazette with intfloat/multilingual-e5-small (118M, 384-d), on this PC's CPU.
Measured: 9.8 passages/s at 512 tokens with other jobs running; 320 tokens are used here (≈1.6x faster; passages are ~350-450 tokens).
Kept local on purpose: the corpus holds personal data (national ID numbers), and loi 2017-020 art. 22 requires notice to the APD
before any transfer abroad (e.g., Kaggle GPUs). Same passages and order as passages.sqlite / vectors-int8.npy. Resumable shards.
Queries must be encoded with the prefix "query: ", passages with "passage: " (model card).
Output: 08-journal-officiel-texte/vectors-e5s.npy (float16, L2-normalised) + shards-e5s/
Usage: nice -n 15 ~/Desktop/aiokay/.venv/bin/python -u -I embed_e5.py
"""
import os, sqlite3, time
import numpy as np

D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
SH = os.path.join(D, "shards-e5s"); SHARD = 4096; MODEL = "intfloat/multilingual-e5-small"


def main():
    import torch
    torch.set_num_threads(8)
    from sentence_transformers import SentenceTransformer
    os.makedirs(SH, exist_ok=True)
    c = sqlite3.connect(f"file:{os.path.join(D, 'passages.sqlite')}?mode=ro", uri=True)
    n = c.execute("select count(*) from passage").fetchone()[0]
    m = SentenceTransformer(MODEL, device="cpu"); m.max_seq_length = 320
    t0 = time.time()
    for s in range(0, n, SHARD):
        fp = os.path.join(SH, f"{s // SHARD:05d}.npy")
        if os.path.exists(fp):
            continue
        T = ["passage: " + r[0] for r in c.execute("select text from passage where id >= ? and id < ? order by id", (s, s + SHARD))]
        V = m.encode(T, batch_size=32, normalize_embeddings=True).astype(np.float16)
        np.save(fp + ".tmp.npy", V); os.replace(fp + ".tmp.npy", fp)
        done = s + len(T); el = time.time() - t0
        print(f"shard {s // SHARD}: {done}/{n}, {len(T) / max(1e-9, el) if s == 0 else 0:.1f} p/s, elapsed {el / 60:.0f} min", flush=True)
    V = np.concatenate([np.load(os.path.join(SH, f"{i:05d}.npy")) for i in range((n + SHARD - 1) // SHARD)])
    assert len(V) == n
    np.save(os.path.join(D, "vectors-e5s.npy"), V); print("done", V.shape)


if __name__ == "__main__":
    main()
