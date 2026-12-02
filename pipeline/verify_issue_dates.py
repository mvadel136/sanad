"""C7: the French and Arabic editions of the same JO issue show different PUBLICATION dates in their headers (issue table, 116 of 852
pairs by majority vote over page headers). The publication date normally starts a text's effect, so a discrepancy matters.
Opus 5.5 reads page 1 of each edition (image only) and copies the issue date and number as printed in the header.
CONFIRMED = both legible and the dates differ; REJECTED = same date (our header reading was wrong). Appends to findings/verified.jsonl.
Usage: ./sanad-run uv run -q --with boto3 --with pillow --with numpy python verify_issue_dates.py --stop-usd 1200
"""
import argparse, json, os, re, sqlite3, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import verify_findings as V
from bench import render
PROMPT = """Image: the first page of an issue of the Journal officiel of Mauritania ({lang} edition).
Copy exactly as printed, from the masthead/header: the issue number and the publication date of the issue (not the date of an act).
JSON only: {{"issue_number_as_printed": "...", "issue_date_as_printed": "...", "legible": "clear|partly|no"}}"""


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stop-usd", type=float, required=True); ap.add_argument("--limit", type=int, default=0); a = ap.parse_args()
    import boto3
    from botocore.config import Config
    cl = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(retries={"max_attempts": 4}, read_timeout=180))
    G = sqlite3.connect(f"file:{os.path.join(V.D, 'legal_graph.sqlite')}?mode=ro", uri=True)
    I = {(i, y, e): (f, d) for f, e, i, y, d in G.execute("select file, edition, issue, year, pub_date from issue where pub_date is not null")}
    pairs = [((i, y), I[(i, y, "fr")], I[(i, y, "ar")]) for (i, y, e) in I if e == "fr" and (i, y, "ar") in I and I[(i, y, "fr")][1] != I[(i, y, "ar")][1]]
    out = os.path.join(V.F, "verified.jsonl")
    done = {json.loads(l)["key"] for l in open(out)} if os.path.exists(out) else set()
    print(len(pairs), "issues with different header dates", flush=True)
    import random; random.seed(7); pairs = sorted(pairs); random.shuffle(pairs); n = 0
    for (iss, yr), (ffr, dfr), (far, dar) in pairs:
        if a.limit and n >= a.limit:
            break
        n += 1
        key = f"C7_issue_date:JO {iss} ({yr})"
        if key in done:
            continue
        if sum(json.loads(l)["cost_usd"] for l in open(os.path.join(HERE, "ledger.jsonl"))) > a.stop_usd - 1:
            sys.exit("stop-usd")
        ev = os.path.join(V.F, "evidence", re.sub(r"[^\w-]", "_", key)); os.makedirs(ev, exist_ok=True)
        reads, cost = {}, 0.0
        for lang, fn in (("fr", ffr), ("ar", far)):
            rel = V.pdf_path(fn)
            pd = {"key": f"verify-{fn[:-4]}-p1", "path": rel, "page": 1}
            img = render(pd, 200, 2000)[0]; open(os.path.join(ev, f"{lang}-{fn[:-4]}-p1.png"), "wb").write(img)
            js, c = V.ask(cl, img, PROMPT.format(lang="French" if lang == "fr" else "Arabic")); cost += c; js = js or {}
            js["date_iso"] = V.iso_of(js.get("issue_date_as_printed"), lang); js["file"] = fn; reads[lang] = js
        fr, ar = reads["fr"], reads["ar"]
        ok = all(x.get("date_iso") and x.get("legible", "clear") in ("clear", "partly") for x in (fr, ar))
        st = "UNCLEAR" if not ok else ("CONFIRMED" if fr["date_iso"] != ar["date_iso"] else "REJECTED")
        rec = {"key": key, "check": "C7_issue_date", "subject": f"JO {iss} ({yr})", "finding": f"header dates FR {dfr} / AR {dar}", "status": st,
               "fr": fr, "ar": ar, "verifier": V.MODEL, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "evidence_dir": os.path.relpath(ev, V.F),
               "cost_usd": round(cost, 4)}
        with open(out, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(st, key, fr.get("issue_date_as_printed"), "|", ar.get("issue_date_as_printed"), flush=True)


if __name__ == "__main__":
    main()
