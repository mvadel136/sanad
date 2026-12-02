"""Free experiment (25 Nov): would matching typed questions to prepared answers BY MEANING (BGE-M3 question-question similarity,
FAQ retrieval as in Sakata et al. SIGIR 2019) reach the 1,185 accepted batch-1 answers, and how often would it mislead?
Inputs: kaggle/out-q/q/{bank,indep}.f16.npy (encoded on Kaggle, same order as kaggle/ds-q/*.jsonl).
Right = the matched prepared answer was written from an act printed on the question's evidence page (or its twin edition).
For unanswerable questions any match is a false match. Usage: python3 faq_match_eval.py
"""
import json, os, sqlite3, collections
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
L = sqlite3.connect(f"file:{D}/legal_graph.sqlite?mode=ro", uri=True)
rd = lambda n: [json.loads(l) for l in open(os.path.join(HERE, "kaggle", "ds-q", f"{n}.jsonl"))]
bank, ind = rd("bank"), rd("indep")
BV = np.load(os.path.join(HERE, "kaggle/out-q/q/bank.f16.npy")).astype(np.float32); IV = np.load(os.path.join(HERE, "kaggle/out-q/q/indep.f16.npy")).astype(np.float32)
full = {q["id"]: q for q in json.load(open(os.path.join(HERE, "answer-bank", "questions-v3-independent.json")))}
twin = {r[0]: r[1] for r in L.execute("select act_id, twin_act_id from work where twin_act_id is not null")}
def gold(q):
    g = set()
    for e in q.get("evidence") or []:
        for aid, tw in L.execute("select distinct a.act_id, w.twin_act_id from article a join work w using(act_id) where w.file=? and a.page=?", (e["file"], e["page"])):
            g.add(aid); g.add(tw)
    g.discard(None); return g
S = IV @ BV.T; top = np.argsort(-S, axis=1)[:, :3]
rows = []
for i, q in enumerate(ind):
    fq = full[q["id"]]; g = gold(fq); unans = fq["category"] == "unanswerable" or not fq.get("evidence")
    hits = [(float(S[i, j]), bank[j]) for j in top[i]]
    ok1 = (not unans) and bool({hits[0][1]["source_act"], twin.get(hits[0][1]["source_act"])} & g)
    ok3 = (not unans) and any({h["source_act"], twin.get(h["source_act"])} & g for _, h in hits)
    rows.append({"id": q["id"], "cat": fq["category"], "lang": q["lang"], "unans": unans, "sim": hits[0][0], "ok1": ok1, "ok3": ok3,
                 "q": q["q"], "match": hits[0][1]["q"], "match_act": hits[0][1]["source_act"], "gold": sorted(g)[:4]})
print(f"{len(rows)} independent questions ({sum(r['unans'] for r in rows)} unanswerable); bank {len(bank)} accepted answers")
print("| threshold | questions with a match | of which right act | wrong act or unanswerable | top-3 has right act |")
print("|---|---|---|---|---|")
for t in (0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9):
    m = [r for r in rows if r["sim"] >= t]
    print(f"| {t} | {len(m)} | {sum(r['ok1'] for r in m)} | {sum(not r['ok1'] for r in m)} | {sum(r['ok3'] for r in m)} |")
print("best possible: right act anywhere in top 1 / top 3 (any similarity):", sum(r["ok1"] for r in rows), "/", sum(r["ok3"] for r in rows))
json.dump(rows, open(os.path.join(HERE, "answer-bank", "faq-match-eval.json"), "w"), ensure_ascii=False, indent=1)
for r in sorted(rows, key=lambda r: -r["sim"])[:12]:
    print(f"{r['sim']:.2f} {'OK ' if r['ok1'] else 'NO '} {r['cat'][:10]:10s} Q: {r['q'][:80]} || BANK: {r['match'][:80]}")
