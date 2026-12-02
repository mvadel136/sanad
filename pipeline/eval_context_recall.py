"""Context recall of the chat pipeline on the 150 independent questions (26 Nov 2026), offline, no model call.
Why: of the 18 answers the blind judge marked wrong or partial (final-x2-judge.jsonl), 9 failed because the key article was not in the
texts given to the model and 2 because the excerpt stopped before it. Anything that changes retrieval or excerpts is measured here first,
and on texts_eval / citizen_check / status_check, before adoption.
Metric: for each answerable question (key.expect_refusal false, with evidence), is the evidence quote in the context?
  quote found = the normalised quote's first 60 characters occur in the normalised context, OR >= 80% of its distinctive words
  (>= 4 letters) occur in ONE context block (OCR differences).
The question translation (SANAD_XLANG) is NOT called: the translation saved in answers-final-x2/<id>.json is reused, so the result is
the configuration judged 132/150. The model call is replaced by an empty answer.
Usage: SANAD_DENSE=1 uv run -q --with numpy --with snowballstemmer --with onnxruntime --with tokenizers --with boto3 \
         python eval_context_recall.py [--stored] [--out file.jsonl] [--ids 316,317]
  --stored : score the contexts saved by the judged run instead of recomputing them (checks the metric itself)
"""
import argparse, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
AB = os.path.join(HERE, "answer-bank")
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def norm(s):
    s = re.sub(r"[-‐]\s*\n\s*", "", s or "").translate(DIG).lower()
    s = re.sub(r"[ً-ْـ]", "", s)
    s = s.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    return re.sub(r"[\W_]+", "", s)


def words(s):
    s = (s or "").translate(DIG).lower()
    s = re.sub(r"[ً-ْـ]", "", s).replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    return {w for w in re.findall(r"\w{4,}", s)}


def found(quote, context):
    nq, nc = norm(quote), norm(context)
    if not nq:
        return None
    if nq[:60] in nc:
        return True
    qw = words(quote)
    if len(qw) < 3:
        return False
    blocks = re.split(r"\n\n\[\d+\] ", context)
    return any(len(qw & words(b)) >= 0.8 * len(qw) for b in blocks)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stored", action="store_true"); ap.add_argument("--out"); ap.add_argument("--ids")
    ap.add_argument("--src", default="answers-final-x2")
    a = ap.parse_args()
    Q = json.load(open(os.path.join(AB, "questions-v3-independent.json")))
    Q = [q for q in Q if not q["key"].get("expect_refusal") and q.get("evidence")]
    if a.ids:
        keep = {int(x) for x in a.ids.split(",")}; Q = [q for q in Q if q["id"] in keep]
    stored = {q["id"]: json.load(open(os.path.join(AB, a.src, f"{q['id']}.json"))) for q in Q}
    if not a.stored:
        os.environ.setdefault("SANAD_KB_DENSE", "off")
        import ask, legal_agent
        XQ = {stored[q["id"]]["question"]: stored[q["id"]].get("cross_lang") for q in Q}
        legal_agent.cross_lang = lambda q: (XQ.get(q), 0.0)
        legal_agent.llm.complete = lambda *x, **k: {"text": "", "in": 0, "out": 0, "cost_usd": 0.0, "model": "none", "stop": None, "latency_s": 0}
        rows, V = ask.load()
        R = (legal_agent.Gazette(dense=False), rows, V, ask.BM25([x[5] for x in rows]))
    res = []; t0 = time.time()
    for q in Q:
        qq = stored[q["id"]]["question"]
        ctx = stored[q["id"]]["context"] if a.stored else legal_agent.run(qq, *R, ledger=False, style="")["context"]
        ev = [found(e.get("quote"), ctx) for e in q["evidence"] if e.get("quote")]
        ok = any(x for x in ev)
        res.append({"id": q["id"], "lang": q["lang"], "found": ok, "n_ev": len(ev), "ctx_chars": len(ctx)})
    n = len(res); k = sum(r["found"] for r in res)
    print(f"evidence quote in context: {k}/{n} ({100 * k / n:.1f}%)  AR {sum(r['found'] for r in res if r['lang'] == 'ar')}/{sum(r['lang'] == 'ar' for r in res)}"
          f"  FR {sum(r['found'] for r in res if r['lang'] != 'ar')}/{sum(r['lang'] != 'ar' for r in res)}  mean context {sum(r['ctx_chars'] for r in res) // n} chars"
          f"  {time.time() - t0:.0f}s")
    print("missed:", ",".join(str(r["id"]) for r in res if not r["found"]))
    if a.out:
        with open(a.out, "w") as f:
            for r in res:
                f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main()
