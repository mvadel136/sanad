"""Real traces of the search pipeline for the "How the AI works" page (27 Nov 2026, plan step C9). Free, offline, no AI call.
For ~10 sample questions it records what each stage really returned, with its scores:
  1 words: the question's words after normalisation, and their French<->Arabic translations from the lexicon mined from linked titles;
  2 word search: the top articles by BM25 (SQLite FTS5) over all article rows of articles-fts.sqlite (count read at build time);
  3 meaning search: the question embedded by the fine-tuned BGE-M3 model (ONNX, CPU), the top articles by cosine similarity;
  4 fusion: the acts and articles finally shown (reciprocal-rank fusion of 2 and 3, legal_agent/article_search rules);
  5 status: each shown act's status today (status engine, legal_graph.status_at), with the text that changed it;
  6 errors: confirmed printing errors (findings/verified.jsonl) about the shown acts;
  7 answer: whether a prepared answer judged correct exists for the question (bank_match), with its id.
Each retrieved article also carries its position in web/data/meaning-map.bin (to ring it on the map).
Output: web/data/ai-trace.json. Usage (from sanad-app/): SANAD_DENSE=1 ../../aws-sandbox-2026-11/ocr-test-2026-11-21/sanad-run uv run -q
  --with fastapi --with uvicorn --with snowballstemmer --with numpy --with pillow --with boto3 --with onnxruntime --with tokenizers
  python server/build_ai_trace.py
"""
import json, os, re, sqlite3, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as S
import article_search as A
import legal_graph
from legal_agent import STOPW

QUESTIONS = [
    "ما هي مدة عطلة الأمومة؟",
    "Quelle est la durée du congé de maternité ?",
    "ولدي عند أمو من بعد الطلاق، أنا بوه نكدر نطلب يجيبوه عندي للزيارة كم مرة؟",
    "La loi n° 2007-048 sur l'esclavage étant toujours en vigueur, quelle peine prévoit-elle aujourd'hui pour la réduction en esclavage ?",
    "Combien de personnes faut-il pour créer une association ?",
    "ما هي غرامة التدخين في الأماكن العمومية حسب قانون التبغ؟",
    "Quelle autorité protège les données personnelles ?",
    "رزقني الله بمولود، ما هو الأجل القانوني للتصريح به في الحالة المدنية؟",
    "Quel est le salaire minimum garanti ?",
    "ما هي عقوبة السرقة؟",
]


def main():
    meta = json.load(open(os.path.join(A.VEC_DIR, "ids.json")))
    import numpy as np
    V = np.load(os.path.join(A.VEC_DIR, "bge-m3.f16.npy"), mmap_mode="r")
    keep = np.concatenate([np.any(np.asarray(V[i:i + 20000]) != 0, axis=1) for i in range(0, len(V), 20000)])
    pos = {int(r): i for i, r in enumerate(r for r, k in zip(meta["ids"], keep) if k)}
    found = {}
    fp = os.path.join(S.FIND, "verified.jsonl")
    if os.path.exists(fp):
        for l in open(fp):
            v = json.loads(l)
            if v.get("status") == "CONFIRMED":
                for aid in re.findall(r"(?:fr|ar):[^\s\"',]+", json.dumps(v, ensure_ascii=False)):
                    found.setdefault(aid, []).append(v.get("kind"))
    today = time.strftime("%Y-%m-%d")
    art_info = lambda rid: S.L.execute("select act_id, art_no, label, page from article where rowid=?", (rid,)).fetchone()
    A.article_hits("warm up", n_acts=1, stopw=STOPW)
    if A.DENSE:
        A.dense_rids("warm up", k=1)
    N_FTS = A.AR.execute("select count(*) from art").fetchone()[0]
    N_DATED = S.L.execute("select count(*) from event where kind in ('amends','completes','repeals','repeals_contrary') and date is not null").fetchone()[0]
    out = []
    for q in QUESTIONS:
        t0 = time.time(); steps = []
        qt = [t for t in dict.fromkeys(A.tokens(q)) if t not in STOPW and t not in A.QSTOP and len(t) > 1]
        tr = list(dict.fromkeys(a for t in qt for a, d in A.LEX.get(t, [])[:2] if d >= A.LEXMIN))
        steps.append({"step": "words", "tokens": qt, "translations": tr[:12], "ms": round((time.time() - t0) * 1000)})
        t1 = time.time()
        allt = list(dict.fromkeys(qt + tr))[:40]
        rows = A.AR.execute("select act_id, art_rowid, bm25(art) from art where art match ? order by bm25(art) limit 8",
                            (" OR ".join(f'"{t}"' for t in allt),)).fetchall() if allt else []
        steps.append({"step": "word_search", "index": f"SQLite FTS5 (BM25) over {N_FTS:,} articles",
                      "top": [{"act_id": a, "rowid": r, "art_no": (art_info(r) or [None, None])[1], "bm25": round(-b, 3), "map": pos.get(r)} for a, r, b in rows],
                      "ms": round((time.time() - t1) * 1000)})
        t2 = time.time()
        dr = A.dense_rids(q, k=8) if A.DENSE else []
        sims = A.dense_sim(q, dr) if dr else {}
        steps.append({"step": "meaning_search", "model": "BGE-M3 fine-tuned on 69,346 question-article pairs (ONNX, CPU), 1,024 dimensions",
                      "top": [{"act_id": (art_info(r) or [None])[0], "rowid": r, "art_no": (art_info(r) or [None, None])[1], "cosine": round(sims.get(r, 0), 4),
                               "map": pos.get(r)} for r in dr], "ms": round((time.time() - t2) * 1000)})
        t3 = time.time()
        hits = A.article_hits(q, n_acts=4, stopw=STOPW)
        shown = [{"act_id": aid, "articles": [{"no": x["no"], "label": x["label"], "page": x["page"]} for x in arts]} for aid, arts in hits]
        steps.append({"step": "fusion", "rule": "reciprocal-rank fusion of the word and meaning rankings; general rules before individual measures; "
                                               "laws before decrees", "shown": shown, "ms": round((time.time() - t3) * 1000)})
        t4 = time.time()
        sts = []
        for s_ in shown:
            st = legal_graph.status_at(S.L, s_["act_id"], today)
            sts.append({"act_id": s_["act_id"], "status": st["status"], "evidence": st["evidence"][:2]})
        steps.append({"step": "status", "engine": f"{N_DATED:,} dated change events; status on the date asked", "acts": sts, "ms": round((time.time() - t4) * 1000)})
        steps.append({"step": "errors", "acts": [{"act_id": s_["act_id"], "confirmed": found.get(s_["act_id"], [])} for s_ in shown]})
        hit, score = S.bank_match(q)
        steps.append({"step": "answer", "prepared": bool(hit), "id": hit.get("id") if hit else None, "match": round(score, 2) if hit else None,
                      "judged": hit.get("judged") if hit else None})
        out.append({"question": q, "lang": "ar" if re.search(r"[؀-ۿ]", q) else "fr", "steps": steps, "total_ms": round((time.time() - t0) * 1000)})
        print(q[:50], "->", [s_["act_id"] for s_ in shown], f"{out[-1]['total_ms']} ms", flush=True)
    json.dump({"generated": time.strftime("%Y-%m-%d"), "corpus": {"pages": json.load(open(os.path.join(S.WEB, "data", "stats.json")))["totals"]["pages"], "acts": S.L.execute("select count(*) from work").fetchone()[0],
               "articles": S.L.execute("select count(*) from article").fetchone()[0], "vectors": len(pos),
               "graph_texts": sqlite3.connect(f"file:{os.path.join(S.D, 'graph.sqlite')}?mode=ro", uri=True).execute("select count(*) from node").fetchone()[0]}, "traces": out}, open(os.path.join(S.WEB, "data", "ai-trace.json"), "w"), ensure_ascii=False, indent=1)
    print("written web/data/ai-trace.json")


if __name__ == "__main__":
    main()
