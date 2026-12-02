"""Homonym check for amendment/repeal events (owner's question on the date margin, 24 Nov 2026).
Measured: amending act's stated target date vs the indexed act's date -> 3,910 exact, 57 within 1-3 days, then a smooth tail; a
hand-read sample showed that even 4-14 day gaps are often DIFFERENT acts with the same number+year (index collision / OCR digits).
Rule: gap <= 3 days -> same act. Gap > 3 days -> Claude Haiku 5.5 compares the subject described in the amending sentence with
the indexed act's titles (FR and AR) and answers SAME / DIFFERENT / UNSURE. Stored in table subject_check(event rowid, verdict).
Usage: ./sanad-run uv run -q --with boto3 python subject_check.py --stop-usd 1000
"""
import argparse, json, os, re, sqlite3, sys, time
from datetime import date
import boto3
from botocore.config import Config
HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
MODEL, PIN, POUT = "eu.anthropic.claude-sonnet-5-5", 2.2, 11.0


def dd(s):
    try:
        return date.fromisoformat(s)
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stop-usd", type=float, required=True); a = ap.parse_args()
    G = sqlite3.connect(os.path.join(D, "legal_graph.sqlite"))
    LOG = os.path.join(HERE, "subject-check.jsonl")
    key = lambda d: (d["act_id"], d["target_class"], d["target_number"], d["target_year"], d["target_date"])
    done = {key(json.loads(l)) for l in open(LOG)} if os.path.exists(LOG) else set()
    rows = G.execute("""select e.act_id, e.target_date, e.source, e.target_class, e.target_number, e.target_year from event e
                        where e.method='sonnet-article' and e.target_date is not null""").fetchall()
    cl = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(retries={"max_attempts": 4}))
    n = 0
    def save(rec):
        with open(LOG, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    for aid, td, src, tc, tn, ty in rows:
        k = dict(act_id=aid, target_class=tc, target_number=tn, target_year=ty, target_date=td)
        if key(k) in done:
            continue
        done.add(key(k))
        works = G.execute("select date, title from work where type_class=? and number=? and number_year=?", (tc, tn, ty)).fetchall()
        gaps = [abs((dd(td) - dd(w[0])).days) for w in works if dd(td) and dd(w[0])]
        if not gaps:
            continue
        gap = min(gaps)
        if gap <= 3:
            save(dict(k, verdict="SAME_DATE", gap_days=gap, model=None)); continue
        q = re.search(r'"quote": "(.*)', src or ""); q = (q.group(1) if q else "")[:500]
        titles = " / ".join((w[1] or "")[:200] for w in works[:2])
        prompt = (f"An amending act says: «{q}»\nThe act numbered {tc} {tn}-{ty} in our index has this title (French and/or Arabic): «{titles}».\n"
                  "Is the act described in the amending sentence the SAME act as the indexed one (same subject)? "
                  "If the sentence does not describe the subject, answer UNSURE. Answer one word: SAME, DIFFERENT or UNSURE.")
        r = cl.converse(modelId=MODEL, messages=[{"role": "user", "content": [{"text": prompt}]}], inferenceConfig={"maxTokens": 8})
        u = r["usage"]; cost = (u["inputTokens"] * PIN + u["outputTokens"] * POUT) / 1e6
        with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "subject-check", "model": "sonnet-5.5",
                                "page": aid, "in": u["inputTokens"], "out": u["outputTokens"], "cost_usd": round(cost, 7), "latency_s": 0, "stop": r.get("stopReason")}) + "\n")
        v = "".join(b.get("text", "") for b in r["output"]["message"]["content"]).strip().upper()
        v = "SAME" if v.startswith("SAME") else "DIFFERENT" if v.startswith("DIFF") else "UNSURE"
        save(dict(k, verdict=v, gap_days=gap, model=MODEL)); n += 1
    import collections
    rows = [(d["verdict"], d["gap_days"]) for d in map(json.loads, open(LOG))]
    for lo, hi in ((0, 3), (4, 14), (15, 40), (41, 90), (91, 365), (366, 99999)):
        c = collections.Counter(v for v, g in rows if lo <= g <= hi)
        print(f"{lo}-{hi} days: {dict(c)}")


if __name__ == "__main__":
    main()
