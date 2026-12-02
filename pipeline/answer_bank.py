"""Answer bank for the Dubai demo (AWS closes 28 Nov): run every question of answer-bank/questions.json through legal_agent.run
and keep the full trace (retrieval lists, sources, STATUT lines, answer, verification, model, cost, time) for offline replay.
Resumable: a question already answered is skipped. Summary: answer-bank/SUMMARY.md (verification and refusal counts).
Usage: ./sanad-run uv run -q --with boto3 --with numpy --with snowballstemmer python answer_bank.py --stop-usd 1000 [--no-dense]
"""
import argparse, collections, hashlib, json, os, re, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ask, legal_agent

B = os.path.join(HERE, "answer-bank")
REFUSE = re.compile(r"non trouvé|ne permettent pas|ne permet pas|aucun extrait ne|لا تتضمن|لم يرد|غير موجود|لا تسمح|لم أجد|لا يمكن", re.I)


def refused(answer):
    """A refusal is stated in the opening verdict (first 250 characters), not in a caveat further down."""
    return bool(REFUSE.search(answer.strip()[:250]))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stop-usd", type=float, required=True); ap.add_argument("--no-dense", action="store_true")
    ap.add_argument("--questions", default="questions.json"); ap.add_argument("--out", default="answers")
    a = ap.parse_args(); OUTD = os.path.join(B, a.out); os.makedirs(OUTD, exist_ok=True)
    Q = json.load(open(os.path.join(B, a.questions)))
    rows, V = ask.load(); bm = ask.BM25([r[5] for r in rows]); G = legal_agent.Gazette(dense=not a.no_dense)
    for q in Q:
        fp = os.path.join(OUTD, f"{q['id']:03d}.json")
        if os.path.exists(fp):
            continue
        if sum(json.loads(l)["cost_usd"] for l in open(os.path.join(HERE, "ledger.jsonl"))) > a.stop_usd - 1:
            sys.exit("stop-usd")
        for attempt in range(10):
            try:
                t = legal_agent.run(q["q"], G, rows, V, bm); break
            except Exception as e:
                print("retry", type(e).__name__, str(e)[:100], flush=True); time.sleep(30)
        else:
            continue
        t.update(id=q["id"], category=q["category"], lang=q["lang"], dense=G.V is not None,
                 refused=refused(t["answer"]))
        t["sha256"] = hashlib.sha256(json.dumps(t, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        json.dump(t, open(fp, "w"), ensure_ascii=False, indent=1)
        print(q["id"], "ok" if t["verify"]["ok"] else "CHECK", "refused" if t["refused"] else "", f"${t['cost_usd']}", flush=True)
    if a.out != "answers":
        print("done", len(os.listdir(OUTD)), "answers in", OUTD); return
    A = [json.load(open(os.path.join(B, "answers", f))) for f in sorted(os.listdir(os.path.join(B, "answers")))]
    for t in A:
        t["refused"] = refused(t["answer"])
        if t.get("context"):
            t["verify"] = legal_agent.verify(t["answer"], t["context"] + "\nQUESTION: " + t["question"])
    MANUAL = {25: "number written in words in the source (« Un Million Deux Cent Quatre Vingt Seize Mille »): faithful",
              95: "article number written in words in the source (« المادة الخامسة والستون والمائتان » = 265): faithful",
              98: "total computed by the model and disclosed as its own calculation"}
    by = collections.defaultdict(lambda: collections.Counter())
    for t in A:
        c = by[t["category"]]; c["n"] += 1; c["verified"] += t["verify"]["ok"]; c["refused"] += t["refused"]
    with open(os.path.join(B, "SUMMARY.md"), "w") as f:
        f.write(f"# Answer bank ({len(A)} answers, {time.strftime('%Y-%m-%d %H:%M')}, cost ${sum(t['cost_usd'] for t in A):.2f})\n\n"
                "verified = every number / act number of the answer is in its extracts. refused = the answer says it is not in the texts.\n\n"
                "| category | n | verified | refused |\n|---|---|---|---|\n")
        for k, c in sorted(by.items()):
            f.write(f"| {k} | {c['n']} | {c['verified']} | {c['refused']} |\n")
        f.write("\n## Answers with unsupported numbers (to check by eye)\n")
        for t in A:
            if not t["verify"]["ok"]:
                f.write(f"- {t['id']}: {t['question'][:90]} -> {t['verify']}" + (f" — **read by hand: {MANUAL[t['id']]}**" if t["id"] in MANUAL else "") + "\n")
    print(open(os.path.join(B, "SUMMARY.md")).read())


if __name__ == "__main__":
    main()
