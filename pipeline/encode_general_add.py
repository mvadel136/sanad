"""Add meaning-search vectors for the articles that the fixed individual-measure rule (article_index.is_individual, 26 Nov) now counts
as general rules, encoded on THIS machine with the same fine-tuned BGE-M3 (ONNX, CPU) and the same text format as the Kaggle encoding
(kaggle/ds/kaggle-articles-normative.jsonl.gz: "<type> <n>-<year> (<date>) | <title> | <label>\\n<text, newlines as spaces>", 512 tokens,
normalised). The 173,698 Kaggle vectors are copied unchanged; the new ones are appended. Output to a staging folder, adopted only after the
tests (texts_eval, citizen_check, eval_context_recall).
Usage: uv run -q --with numpy --with onnxruntime --with tokenizers python encode_general_add.py <new articles-fts.sqlite> <out dir>
"""
import json, os, re, shutil, sqlite3, sys, time

import numpy as np

D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
SRC = os.environ.get("SANAD_VEC_SRC") or os.path.join(D, "vectors-bge-m3-ft", "vectors")
ONNX = os.path.join(D, "models", "bge-m3-sanad-ft", "onnx", "model.onnx")
ARN = {"décret": "مرسوم", "arrêté": "مقرر", "loi": "قانون", "ordonnance": "أمر", "décision": "قرار", "circulaire": "تعميم"}


def main():
    new_fts, out = sys.argv[1], sys.argv[2]
    ids = json.load(open(os.path.join(SRC, "ids.json")))
    have = set(ids["ids"])
    N = sqlite3.connect(f"file:{new_fts}?mode=ro", uri=True)
    G = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True)
    rids = [int(r) for (r,) in N.execute("select art_rowid from art where individual=0") if int(r) not in have]
    print(len(rids), "general articles without a vector", flush=True)
    texts = []
    for rid in rids:
        r = G.execute("select a.act_id, a.label, a.text, w.type_class, w.number, w.number_year, w.date, w.title from article a join work w using(act_id) where a.rowid=?", (rid,)).fetchone()
        aid, lab, tx, tc, n, y, d, ti = r
        typ = ARN.get(tc, tc) if aid.startswith("ar:") else tc
        texts.append(f"{typ} {n}-{y} ({d}) | {ti} | {lab}\n{re.sub(chr(10), ' ', tx or '')}")
    import onnxruntime as ort
    from tokenizers import Tokenizer
    so = ort.SessionOptions(); so.intra_op_num_threads = int(os.environ.get("SANAD_DENSE_THREADS", "4"))
    s = ort.InferenceSession(ONNX, so, providers=["CPUExecutionProvider"])
    tok = Tokenizer.from_file(os.path.join(os.path.dirname(ONNX), "tokenizer.json")); tok.enable_truncation(512)
    V = np.zeros((len(texts), 1024), dtype=np.float32); t0 = time.time()
    for i, t in enumerate(texts):
        e = tok.encode(t)
        v = s.run(["sentence_embedding"], {"input_ids": np.array([e.ids], dtype=np.int64), "attention_mask": np.array([e.attention_mask], dtype=np.int64)})[0][0]
        V[i] = v / np.linalg.norm(v)
        if i % 100 == 0:
            print(f"{i}/{len(texts)} {time.time() - t0:.0f}s", flush=True)
    os.makedirs(out, exist_ok=True)
    old = np.load(os.path.join(SRC, "bge-m3.f16.npy"))
    np.save(os.path.join(out, "bge-m3.f16.npy"), np.concatenate([old, V.astype(np.float16)]))
    meta = dict(ids); meta["ids"] = ids["ids"] + rids
    meta["added_2026_11_26"] = {"n": len(rids), "how": "encode_general_add.py, fine-tuned ONNX on CPU, articles of acts no longer counted as individual measures"}
    occ, keymap = {}, {}
    for rid, aid, n in G.execute("select rowid, act_id, art_no from article order by rowid"):
        k = (aid, n); occ[k] = occ.get(k, 0) + 1; keymap[rid] = [aid, n, occ[k]]
    meta["keys"] = [keymap.get(int(r)) for r in meta["ids"]]
    meta["keys_note"] = "keys[i] = [act_id, art_no, occurrence] of ids[i] in legal_graph.sqlite as of 26 Nov 2026"
    json.dump(meta, open(os.path.join(out, "ids.json"), "w"))
    for f in os.listdir(SRC):
        if f not in ("bge-m3.f16.npy", "ids.json"):
            shutil.copy(os.path.join(SRC, f), out)
    print(f"done: {len(old)} + {len(rids)} vectors -> {out} ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
