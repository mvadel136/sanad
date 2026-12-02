"""Encode the test questions with multilingual-e5-small ("query: " prefix) for the offline act-level evaluation. Run with the
existing LexMR environment (torch CPU): ~/Desktop/aiokay/.venv/bin/python -I e5_query_vecs.py  -> results/e5-queries.npy"""
import json, os
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
import torch; torch.set_num_threads(3)
from sentence_transformers import SentenceTransformer
Q = json.load(open(os.path.join(HERE, "retrieval-eval.json")))
m = SentenceTransformer("intfloat/multilingual-e5-small", device="cpu")
V = m.encode(["query: " + q["q"] for q in Q], normalize_embeddings=True).astype(np.float32)
np.save(os.path.join(HERE, "results", "e5-queries.npy"), V); json.dump([q["id"] for q in Q], open(os.path.join(HERE, "results", "e5-queries-ids.json"), "w"))
print(V.shape)
