"""Prepared answers in bulk: the same pipeline as answer_bank.py (legal_agent.run: retrieval + status engine + number check +
full trace), several questions at a time in ONE process (indexes loaded once). Questions come from knowledge cards
(answer-bank/questions-bulk*.json, each with the act and article the card says answers it).
Kept as-is; a later filter decides what the app shows (answer cites the source act, number check passes, not a refusal).
Usage: ./sanad-run uv run -q --with boto3 --with numpy --with snowballstemmer python bulk_answers.py --questions questions-bulk1.json --out answers-bulk1 --stop-usd 2300 --workers 6
"""
import argparse, concurrent.futures as cf, hashlib, json, os, sys, threading, time

HERE = os.path.dirname(os.path.abspath(__file__)); B = os.path.join(HERE, "answer-bank"); sys.path.insert(0, HERE)
import ask, legal_agent
from answer_bank import refused



def ledger_total():
    return sum(json.loads(l)["cost_usd"] for l in open(os.path.join(HERE, "ledger.jsonl")) if l.strip())


W = {}
FORCE = os.environ.get("SANAD_FORCE_SOURCE", "1") == "1"


def init():
    W["rows"], W["V"] = ask.load(); W["bm"] = ask.BM25([r[5] for r in W["rows"]]); W["G"] = legal_agent.Gazette(dense=True)


def job(args):
    q, OUTD, stop = args
    fp = os.path.join(OUTD, f"{q['id']}.json")
    if os.path.exists(fp):
        return "skip"
    if ledger_total() > stop - 1:
        return "STOP"
    for attempt in range(3):
        try:
            t = legal_agent.run(q["q"], W["G"], W["rows"], W["V"], W["bm"], force_acts=[q["source_act"]] if FORCE and q.get("source_act") else None); break
        except Exception as e:
            if "ExpiredToken" in str(e):
                return "EXPIRED"
            with open(os.path.join(OUTD, "_errors.log"), "a") as f:
                f.write(f"{q['id']} {type(e).__name__}: {str(e)[:300]}\n")
            time.sleep(20 * (attempt + 1))
    else:
        return "ERR"
    t.update(id=q["id"], category=q.get("category"), lang=q.get("lang"), source_act=q.get("source_act"),
             source_article=q.get("source_article"), refused=refused(t["answer"]))
    t["sha256"] = hashlib.sha256(json.dumps(t, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    json.dump(t, open(fp, "w"), ensure_ascii=False, indent=1)
    return "ok" if t["verify"]["ok"] and not t["refused"] else ("refused" if t["refused"] else "check")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--questions", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--stop-usd", type=float, required=True); ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args(); OUTD = os.path.join(B, a.out); os.makedirs(OUTD, exist_ok=True)
    Q = json.load(open(os.path.join(B, a.questions)))
    n = 0; c = {}
    with cf.ProcessPoolExecutor(a.workers, initializer=init) as ex:
        for res in ex.map(job, [(q, OUTD, a.stop_usd) for q in Q]):
            n += 1; c[res] = c.get(res, 0) + 1
            if res in ("STOP", "EXPIRED"):
                print(res, flush=True); ex.shutdown(cancel_futures=True); break
            if n % 50 == 0:
                print(f"{n}/{len(Q)} {c} ledger ${ledger_total():.2f}", flush=True)
    print("done", n, c, f"ledger ${ledger_total():.2f}")


if __name__ == "__main__":
    main()
