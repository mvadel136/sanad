"""Plan step A6 (free, no AI): which prepared answers may go into the app.
Accepted = (1) not a refusal, (2) number check passed (every number and act number in the answer is in the sources),
(3) the answer cites the act the question was written from (or its twin in the other language edition).
Act numbers are compared as (number, year) pairs: "loi n° 93-15", "2021-004", "15-1993" and Arabic digits all match.
Output: answer-bank/accepted-<dir>.json (ids + reasons) and a summary line. Usage: python3 accept_answers.py answers-bulk1
"""
import glob, json, os, re, sqlite3, sys, collections

HERE = os.path.dirname(os.path.abspath(__file__)); B = os.path.join(HERE, "answer-bank")
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
PAIR = re.compile(r"(?<!\d)(\d{1,4})\s*[-–/.]\s*(\d{1,4})(?!\d)")


def key(num, year):
    return int(num), int(year) % 100


def act_key(aid):
    m = re.match(r"^\w+:[^:]+:(\d+)-(\d{4})$", aid or "")
    return key(m.group(1), m.group(2)) if m else None


def cited(text):
    out = set()
    for a, b in PAIR.findall((text or "").translate(DIG)):
        for num, year in ((b, a), (a, b)):
            if len(year) in (2, 4) and (len(year) == 2 or 1940 <= int(year) <= 2030):
                out.add(key(num, year))
    return out


def main():
    d = sys.argv[1]
    L = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True)
    twin = {r[0]: r[1] for r in L.execute("select act_id, twin_act_id from work where twin_act_id is not null")}
    c = collections.Counter(); acc = []; by = collections.defaultdict(collections.Counter)
    for f in sorted(glob.glob(os.path.join(B, d, "*.json"))):
        r = json.load(open(f)); c["answers"] += 1
        src = r.get("source_act"); keys = {k for k in (act_key(src), act_key(twin.get(src))) if k}
        ref = bool(r.get("refused")); ok = bool((r.get("verify") or {}).get("ok")); cites = bool(keys & cited(r.get("answer")))
        no_key = not keys
        c["refused"] += ref; c["number check failed"] += not ok; c["cites source act"] += cites; c["source act has no number"] += no_key
        good = (not ref) and ok and cites
        by[r.get("lang")]["n"] += 1; by[r.get("lang")]["acc"] += good
        if good:
            acc.append(r["id"])
    json.dump({"dir": d, "accepted_ids": acc, "counts": c}, open(os.path.join(B, f"accepted-{d}.json"), "w"), ensure_ascii=False)
    n = c["answers"]
    print(f"{d}: {n} answers | accepted {len(acc)} ({100 * len(acc) / n:.1f}%) | refused {c['refused']} | number check failed {c['number check failed']} | "
          f"cites source {c['cites source act']} | source without number {c['source act has no number']} | "
          + " ".join(f"{k} {v['acc']}/{v['n']}" for k, v in by.items()))


if __name__ == "__main__":
    main()
