"""Image verification of C6 hierarchy candidates (a décret/arrêté that modifies a loi/ordonnance/décret). Opus 5.5 reads the
page image(s) of the amending act only (never our text) and copies: the act's heading, and the sentence(s) where it modifies,
completes, repeals or defers another text, with that text's type and number. Code confirms if the heading type is lower in the
hierarchy than the target type. Output appended to 04-analyse/findings/verified.jsonl (check C6_hierarchy) + evidence images.
Usage: ./sanad-run uv run -q --with boto3 --with pillow --with numpy python verify_hierarchy.py --stop-usd 1200
"""
import argparse, json, os, re, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import verify_findings as V
from bench import render, split_halves
CASES = [
    ("décret 96-2004", "mauritanie-jo-2005-1088.pdf", 7, "ordonnance", "89-012"),
    ("décret 153-1989", "mauritanie-jo-1989-740.pdf", 4, "ordonnance", "85-153"),
    ("décret 116-2019", "mauritanie-jo-2019-1451.pdf", 7, "loi", "2018-039"),
    ("arrêté 684-2016", "mauritanie-jo-2017-1383.pdf", 7, "décret", "2016-013"),
]
PROMPT = """Image: page(s) of the Journal officiel of Mauritania.
1. Copy exactly as printed the heading of the act that contains a provision modifying, completing, repealing or deferring {ttype} n° {tnum}
   (type, number, date of that act).
2. Copy exactly the sentence(s) of that act which modify / complete / repeal / defer {ttype} n° {tnum}.
3. Give the type of the act that does it (loi, ordonnance, décret, arrêté, décision) and of the text it changes.
JSON only: {{"heading_as_printed": "...", "act_type": "...", "sentence_as_printed": "...", "target_as_printed": "...", "target_type": "...", "found": true/false}}"""
RANK = {"loi": 3, "ordonnance": 3, "décret": 2, "arrêté": 1, "décision": 0}


def cases_from_audit():
    """All C6 candidates of audit.sqlite as (subject, file, page, target type, target number), one per act pair."""
    import sqlite3
    c = sqlite3.connect(f"file:{os.path.join(V.D, 'audit.sqlite')}?mode=ro", uri=True); seen, out = set(), []
    for subj, det, w1 in c.execute("select subject, detail, where1 from candidate where check_id='C6_hierarchy'"):
        m = re.match(r"\S+ \S+ (\S+) (\d+)-(\d{4})", det)
        if not m or not w1:
            continue
        tt, tn, ty = m.groups(); fn, p = w1.rsplit(" p.", 1)
        k = (subj, tt, tn, ty)
        if k not in seen:
            seen.add(k); out.append((subj.replace(":", " ", 1).split(":")[0].replace("-None", ""), fn, int(p), tt, f"{tn}-{ty}"))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stop-usd", type=float, required=True); ap.add_argument("--from-audit", action="store_true")
    a = ap.parse_args()
    global CASES
    if a.from_audit:
        done = {json.loads(l)["key"] for l in open(os.path.join(V.F, "verified.jsonl"))}
        CASES = [c_ for c_ in cases_from_audit() if f"C6_hierarchy:{c_[0]}" not in done]
        print(len(CASES), "new hierarchy cases to verify", flush=True)
    import boto3
    from botocore.config import Config
    cl = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(retries={"max_attempts": 4}, read_timeout=180))
    out = os.path.join(V.F, "verified.jsonl")
    for subj, fn, p, ttype, tnum in CASES:
        rel = V.pdf_path(fn); ev = os.path.join(V.F, "evidence", re.sub(r"[^\w-]", "_", f"C6_hierarchy:{subj}")); os.makedirs(ev, exist_ok=True)
        res, cost = None, 0.0
        for pg in (p, p - 1, p + 1):
            pd = {"key": f"verify-{fn[:-4]}-p{pg}", "path": rel, "page": pg}
            try:
                imgs = split_halves(pd, 300)
            except Exception:
                continue
            js, c = V.ask(cl, imgs, PROMPT.format(ttype=ttype, tnum=tnum)); cost += c
            if js and js.get("found"):
                res = dict(js, page=pg); open(os.path.join(ev, f"{fn[:-4]}-p{pg}.png"), "wb").write(render(pd, 200, 2000)[0]); break
        st = "UNCLEAR"
        if res:
            at = (res.get("act_type") or "").lower().replace("decret", "décret").replace("arrete", "arrêté")
            tt = (res.get("target_type") or "").lower().replace("decret", "décret")
            st = "CONFIRMED" if at in RANK and tt in RANK and RANK[at] < RANK[tt] else "REJECTED"
        rec = {"key": f"C6_hierarchy:{subj}", "check": "C6_hierarchy", "subject": subj, "finding": f"{subj} modifies {ttype} {tnum}", "status": st,
               "reading": res, "file": fn, "verifier": V.MODEL, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "evidence_dir": os.path.relpath(ev, V.F), "cost_usd": round(cost, 4)}
        with open(out, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(st, subj, "|", (res or {}).get("heading_as_printed"), "|", ((res or {}).get("sentence_as_printed") or "")[:160])


if __name__ == "__main__":
    main()
