"""Measure point-in-time answers on temporal-eval.json (65 questions from verified full repeals), WITH and WITHOUT the status
engine (exact act lookup + STATUT À LA DATE lines), same retrieval otherwise. Scoring (deterministic, then a sample read by hand):
  T1 (still in force after the repeal?)  correct = says it was no longer in force / repealed AND names the repealing act
  T2 (in force before the repeal?)       correct = says it was in force (or presumed in force) and does not say it was repealed by then
  T3 (repealed by which text?)           correct = names the repealing act's number
Output: results/temporal-eval-<mode>.json and a summary line per mode.
Usage: ./sanad-run uv run -q --with boto3 --with numpy --with snowballstemmer python eval_temporal.py [--modes status,nostatus] [--dense]
"""
import argparse, json, os, re, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ask, legal_agent
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
NOT_IN_FORCE = re.compile(r"n.(?:était|est) plus en vigueur|n.était pas (?:encore )?en vigueur|abrog|ألغ|ملغى|لم يعد ساري|لم يكن ساري|غير ساري|ألغي", re.I)
IN_FORCE = re.compile(r"(?<!n'était )(?<!plus )en vigueur|^\W*(?:réponse\W*)?oui|ساري|سار[يٍ]|نافذ|^\W*(?:الجواب\W*)?نعم|rien n.indique qu.il (?:ait été|était) abrog|ne semble pas (?:avoir été )?abrog", re.I | re.M)


def names(ans, ex):
    """The answer names the act: number with its year in any printed form (2019-037, 037-2019, 19-037, 66.074, 82/139)."""
    a = re.sub(r"\s+", "", ans.translate(DIG)).replace("–", "-")
    for e in ex:
        n, y = e.split("-")
        n = str(int(n)) if n.isdigit() else n
        for yy in (y, y[2:]):
            if re.search(rf"(?<!\d)0*{n}[-/.]{yy}(?!\d)|(?<!\d){yy}[-/.]0*{n}(?!\d)", a):
                return True
    return False


ABSTAIN = re.compile(r"ne permettent pas|ne permet pas|impossible de|pas possible de|non trouvé|ne peut pas être|لا تسمح|لا يمكن|غير ممكن|لم يرد|بالجزم", re.I)
NEG = re.compile(r"^\W*(?:\w+\W*){0,3}?(?:non\b|لا\b)|n.(?:était|est) plus en vigueur|n.était pas en vigueur|لم يكن ساري|لم يعد ساري|كان ملغ|abrogé|أُ?لغ", re.I)
POS = re.compile(r"^\W*(?:\w+\W*){0,3}?(?:oui\b|نعم\b)|était (?:bien )?en vigueur|présumé en vigueur|كان ساري|يعتبر ساري|سارياً", re.I)


def score(t, ans):
    """correct / abstained / wrong. The verdict must be in the opening sentences (first 250 characters)."""
    head = ans.strip()[:250]
    if ABSTAIN.search(head):
        return "abstained"
    if t["kind"] == "T3":
        return "correct" if names(ans, t["expect_any"]) else "wrong"
    if t["kind"] == "T1":
        return "correct" if NEG.search(head) and not POS.search(head[:60]) and names(ans, t["expect_any"]) else "wrong"
    return "correct" if POS.search(head) and not re.search(r"n.(?:était|est) plus en vigueur|n.était pas en vigueur|لم يكن ساري|لم يعد ساري", head) else "wrong"


def rescore():
    T = {str(t["id"]): t for t in json.load(open(os.path.join(HERE, "temporal-eval.json")))}
    import glob, collections
    for fp in sorted(glob.glob(os.path.join(HERE, "results", "temporal-eval-*.json"))):
        R = json.load(open(fp)); c = collections.Counter(); n = collections.Counter()
        for k, r in R.items():
            r["grade"] = score(T[k], r["answer"]); r["ok"] = r["grade"] == "correct"; n[r["kind"]] += 1; c[(r["kind"], r["grade"])] += 1
        json.dump(R, open(fp, "w"), ensure_ascii=False, indent=1)
        g = collections.Counter(r["grade"] for r in R.values()); N = len(R)
        print(os.path.basename(fp), f"correct {g['correct']}/{N} = {g['correct'] / N:.1%} | abstained {g['abstained']} | wrong {g['wrong']} | "
              + " ".join(f"{k}: {c[(k, 'correct')]}/{n[k]}" for k in sorted(n)))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--modes", default="status,nostatus"); ap.add_argument("--dense", action="store_true")
    ap.add_argument("--rescore", action="store_true"); ap.add_argument("--redo", default="", help="comma list of question ids to run again")
    a = ap.parse_args()
    if a.rescore:
        return rescore()
    T = json.load(open(os.path.join(HERE, "temporal-eval.json")))
    rows, V = ask.load(); bm = ask.BM25([r[5] for r in rows]); G = legal_agent.Gazette(dense=a.dense)
    for mode in a.modes.split(","):
        out_p = os.path.join(HERE, "results", f"temporal-eval-{mode}{'-dense' if a.dense else ''}.json")
        R = json.load(open(out_p)) if os.path.exists(out_p) else {}
        for t in T:
            if str(t["id"]) in R and str(t["id"]) not in a.redo.split(","):
                continue
            for attempt in range(6):
                try:
                    tr = legal_agent.run(t["q"], G, rows, V, bm, use_status=(mode == "status")); break
                except Exception as e:
                    print("retry", type(e).__name__, flush=True); time.sleep(20)
            else:
                continue
            R[str(t["id"])] = {"q": t["q"], "kind": t["kind"], "lang": t["lang"], "answer": tr["answer"], "grade": score(t, tr["answer"]), "ok": score(t, tr["answer"]) == "correct",
                               "status_lines": tr["status_lines"][:3], "parsed": tr.get("parsed"), "cost": tr["cost_usd"], "verify": tr["verify"]}
            json.dump(R, open(out_p, "w"), ensure_ascii=False, indent=1)
        import collections
        c = collections.Counter(); n = collections.Counter()
        for r in R.values():
            n[r["kind"]] += 1; c[r["kind"]] += r["ok"]
        tot = sum(c.values()) / max(1, sum(n.values()))
        print(f"{mode}: {sum(c.values())}/{sum(n.values())} = {tot:.1%} | " + " ".join(f"{k} {c[k]}/{n[k]}" for k in sorted(n)) + f" | cost ${sum(r['cost'] for r in R.values()):.2f}", flush=True)


if __name__ == "__main__":
    main()
