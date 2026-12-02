"""Grade the answers to the independent test set v3 (answer-bank/questions-v3-independent.json -> answer-bank/answers-v3/).
Layer 1 (this script, deterministic): every key token present ("a|b" = either), no forbidden token, refusal when a refusal is
expected (and no refusal otherwise). Writes answer-bank/v3-grading-input.jsonl for layer 2 (an independent judge, not the
answering model), and answer-bank/V3-AUTO.md with counts per category and language.
Usage: ~/venvs/general/bin/python -I grade_v3.py
"""
import collections, json, os, re, sys, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__)); B = os.path.join(HERE, "answer-bank")
sys.path.insert(0, HERE)
from answer_bank import refused

DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def norm(s):
    s = unicodedata.normalize("NFKC", s or "").translate(DIG).lower()
    s = re.sub(r"(?<=\d)[\s  .](?=\d{3}(?!\d))", "", s)
    s = re.sub(r"[إأآا]", "ا", s).replace("ى", "ي").replace("ة", "ه")
    s = re.sub(r"[ً-ْـ]", "", s)
    return re.sub(r"\s+", " ", s)


def has(ans, tok):
    a = norm(ans)
    return any(norm(t).strip() and norm(t).strip() in a for t in tok.split("|"))


def main():
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", default="answers-v3"); ap.add_argument("--tag", default="v3"); a = ap.parse_args()
    Q = {q["id"]: q for q in json.load(open(os.path.join(B, "questions-v3-independent.json")))}
    rows, by = [], collections.defaultdict(collections.Counter)
    for qid, q in sorted(Q.items()):
        fp = os.path.join(B, a.dir, f"{qid:03d}.json")
        if not os.path.exists(fp):
            continue
        t = json.load(open(fp)); ans = t["answer"]; k = q["key"]
        miss = [x for x in k.get("must_include", []) if not has(ans, x)]
        bad = [x for x in k.get("must_not_include", []) if has(ans, x)]
        ref = refused(ans)
        if k.get("expect_refusal"):
            auto = "pass" if ref else "fail"
        elif q["category"] == "false-premise":
            auto = "judge"
        else:
            auto = "pass" if not miss and not bad and not ref else "fail"
        c = by[(q["category"], q["lang"])]; c["n"] += 1; c[auto] += 1; c["verified_numbers"] += t["verify"]["ok"]
        rows.append({"id": qid, "lang": q["lang"], "category": q["category"], "dialect": q.get("dialect", False), "q": q["q"], "key": k,
                     "evidence": q.get("evidence", []), "answer": ans, "auto": auto, "missing": miss, "forbidden_found": bad, "refused": ref,
                     "numbers_verified": t["verify"]["ok"], "unsupported": t["verify"], "sources": [f"{s.get('source')} p.{s.get('page')}" for s in t["sources"]],
                     "status_lines": t.get("status_lines", [])[:4], "cost_usd": t["cost_usd"]})
    with open(os.path.join(B, f"{a.tag}-grading-input.jsonl"), "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tot = collections.Counter()
    for c in by.values():
        tot.update(c)
    with open(os.path.join(B, f"{a.tag.upper()}-AUTO.md"), "w") as f:
        f.write(f"# Test set v3, layer 1 (automatic, strict): {len(rows)} answers, cost ${sum(r['cost_usd'] for r in rows):.2f}\n\n"
                "pass = all key tokens present, no forbidden token, refusal only when expected. judge = needs reading (false premise).\n"
                "This layer is strict on wording: a right answer phrased differently fails here; layer 2 (independent judge) decides.\n\n"
                "| category | lang | n | pass | fail | judge | numbers verified |\n|---|---|---|---|---|---|---|\n")
        for (cat, lg), c in sorted(by.items()):
            f.write(f"| {cat} | {lg} | {c['n']} | {c['pass']} | {c['fail']} | {c['judge']} | {c['verified_numbers']} |\n")
        f.write(f"| **all** | | {tot['n']} | {tot['pass']} | {tot['fail']} | {tot['judge']} | {tot['verified_numbers']} |\n")
    print(open(os.path.join(B, f"{a.tag.upper()}-AUTO.md")).read())


if __name__ == "__main__":
    main()
