"""How well do event_check.py's rules separate right from wrong events? Uses the 40 events an independent judge graded
(cards/engine-judge.jsonl) and a database where event_check.py has run. Reports: kept-correct, kept-wrong, flagged-correct, flagged-wrong.
Usage: python3 eval_event_check.py CHECKED.sqlite
"""
import json, os, sqlite3, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__))
c = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
J = [json.loads(l) for l in open(os.path.join(HERE, "cards", "engine-judge.jsonl"))]
m = collections.Counter(); miss = []
for j in J:
    tc, ny = j["target"].split(" ", 1); n, y = ny.rsplit("-", 1)
    rows = c.execute("select kind, method from event where act_id=? and target_class=? and cast(target_number as text)=? and cast(target_year as text)=? and kind like ?",
                     (j["act_id"], tc, n, y, j["effect"].split("_")[0] + "%")).fetchall()
    if not rows:
        miss.append(j["act_id"]); continue
    flagged = all(k.endswith("_unverified") for k, _ in rows)
    m[("flagged" if flagged else "kept", "correct" if j["verdict"] == "CORRECT" else "wrong")] += 1
print(dict(m), "| not found:", miss)
kc, kw = m[("kept", "correct")], m[("kept", "wrong")]
print(f"kept: {kc + kw}, of which correct {kc} ({100 * kc / max(1, kc + kw):.0f}%); correct events lost: {m[('flagged', 'correct')]}")
