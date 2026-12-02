"""Score the IGE assistant on eval_questions.json (answers known from the verified findings). Saves every answer with its sources.
Usage: ./sanad-run uv run --with boto3 --with numpy python eval_assistant.py
Pass rule: the answer contains one of expect_any, plus (if given) one of each group in expect_all_any / all of expect_all;
refusal questions pass when the answer says it is not found / not available.
"""
import json, os, sys, re, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ask import load, BM25, answer

HERE = os.path.dirname(os.path.abspath(__file__))
REFUSAL = re.compile(r"non trouv|pas (?:d'information|trouvé|mentionn|dans les (?:extraits|textes))|ne (?:permettent|contiennent) pas|aucun (?:extrait|élément)|"
                     r"لا تتضمن|لم (?:يرد|أجد|يتم العثور)|غير متوفر", re.I)
Q = json.load(open(os.path.join(HERE, "eval_questions.json")))
rows, V = load(); bm = BM25([r[5] for r in rows])
res, ok, tot_cost = [], 0, 0.0
for q in Q:
    for attempt in range(6):
        try:
            text, hits, cost = answer(q["q"], rows, V, bm); break
        except Exception as e:
            print(f"   network/API error ({type(e).__name__}), retry {attempt + 1}/6 in 60 s", flush=True); time.sleep(60)
    else:
        text, hits, cost = "ERROR: no answer (network)", [], 0.0
    tot_cost += cost
    if q.get("expect_refusal"):
        passed = bool(REFUSAL.search(text))
    else:
        passed = any(s in text for s in q.get("expect_any", [])) and all(s in text for s in q.get("expect_all", [])) \
                 and all(any(s in text for s in g) for g in q.get("expect_all_any", []))
    ok += passed
    res.append({"id": q["id"], "q": q["q"], "passed": passed, "answer": text,
                "sources": [f"{h[1]} | {h[2]} p.{h[3]}" for h in hits]})
    print(f"{q['id']:>2} {'PASS' if passed else 'FAIL'}  {q['q'][:70]}", flush=True)
os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
json.dump(res, open(os.path.join(HERE, "results", "eval-assistant.json"), "w"), ensure_ascii=False, indent=1)
print(f"\nSCORE {ok}/{len(Q)}  cost ${tot_cost:.3f}")
