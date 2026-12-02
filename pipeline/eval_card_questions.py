"""Search regression on everyday questions written from knowledge cards (answer-bank/questions-bulk1.json: each has the act it
was written from). Metric: the source act (or its twin in the other edition) is among the acts the no-AI article search
returns (top 1 / top 4). Free, offline. Settings via environment (SANAD_DENSE, SANAD_DENSEW, SANAD_CARDW).
Caveat: questions were written from the act's own text, so they share its wording more than real citizen questions do.
Usage: uv run -q --with boto3 --with numpy --with snowballstemmer --with onnxruntime --with tokenizers python eval_card_questions.py [--n 400]
"""
import argparse, json, os, random, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import article_search as A
from legal_agent import STOPW


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=400); a = ap.parse_args()
    Q = json.load(open(os.path.join(HERE, "answer-bank", "questions-bulk1.json")))
    random.seed(7); Q = random.sample(Q, min(a.n, len(Q)))
    twin = {r[0]: r[1] for r in A.L.execute("select act_id, twin_act_id from work where twin_act_id is not null")}
    c = {"n": 0, "top1": 0, "top4": 0}; by = {}
    for q in Q:
        gold = {q["source_act"], twin.get(q["source_act"])}
        acts = [aid for aid, _ in A.article_hits(q["q"], 4, frozenset(STOPW))]
        c["n"] += 1; c["top1"] += bool(acts[:1] and acts[0] in gold); c["top4"] += bool(set(acts) & gold)
        b = by.setdefault(q["lang"], [0, 0]); b[0] += 1; b[1] += bool(set(acts) & gold)
    print(f"DENSE={A.DENSE} DENSEW={A.DENSEW} CARDW={A.CARDW}: n {c['n']} source act top1 {c['top1'] / c['n']:.3f} top4 {c['top4'] / c['n']:.3f} | "
          + " ".join(f"{k} top4 {v[1] / v[0]:.3f} (n {v[0]})" for k, v in by.items()))


if __name__ == "__main__":
    main()
