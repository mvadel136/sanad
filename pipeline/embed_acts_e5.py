"""Plan task 6 (light version, owner's PC protected): OFFLINE dense vectors at ACT level with multilingual-e5-small.
Unit = "type number-year date — issuer — title" + the first ~600 characters of the act text (legal_graph.act_text).
44,789 units x 256 tokens instead of 273,543 passages x 512: about 1/12 of the CPU work. Runs with a hard CPU/RAM cap.
Why act level: retrieval by legal unit is the strongest structure signal for statutes (RESEARCH-LEGAL-RAG §2), and the
answer page is the act's page. Queries: prefix "query: ".
Output: 08-journal-officiel-texte/vectors-acts-e5s.npy (float16) + acts-e5s-ids.json (act_id order)
Usage (capped): systemd-run --user -p CPUQuota=300% -p MemoryMax=2500M -p Nice=19 ~/Desktop/aiokay/.venv/bin/python -u -I embed_acts_e5.py
"""
import json, os, sqlite3, time
import numpy as np

D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")


def unit_texts():
    g = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True)
    a = sqlite3.connect(f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro", uri=True)
    issuer = {k: (s or "") for k, s in a.execute("select act_id, sector from act")}
    ids, T = [], []
    for aid, tc, num, yr, date, title, text in g.execute(
            "select w.act_id, w.type_class, w.number, w.number_year, w.date, w.title, t.text from work w left join act_text t using(act_id)"):
        body = (text or "")[:600].replace("\n", " ")
        ids.append(aid); T.append(f"passage: {tc} {num}-{yr} {date or ''} — {issuer.get(aid, '')} — {title or ''} {body}")
    return ids, T


def main():
    import torch
    torch.set_num_threads(3)
    from sentence_transformers import SentenceTransformer
    ids, T = unit_texts(); t0 = time.time()
    m = SentenceTransformer("intfloat/multilingual-e5-small", device="cpu"); m.max_seq_length = 256
    V = m.encode(T, batch_size=32, normalize_embeddings=True, show_progress_bar=False).astype(np.float16)
    np.save(os.path.join(D, "vectors-acts-e5s.npy"), V); json.dump(ids, open(os.path.join(D, "acts-e5s-ids.json"), "w"))
    print(f"{len(ids)} acts -> {V.shape} in {(time.time() - t0) / 60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
