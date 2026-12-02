"""B2: structure the Gazette acts that concern the IGE, one Gazette issue at a time (text only, Claude Sonnet 5.5 on Bedrock).
Input: for each issue with confirmed IGE pages, the text of the pages read (GPT-6.2 Sol OCR) or, for born-digital French pages,
the PDF text layer. Output: structured/<issue>.json (raw response kept) + ledger.jsonl lines (variant 'struct').
Usage: ./sanad-run uv run --with boto3 python structure_acts.py --stop-usd 175 [--limit N] [--workers 6]
"""
import argparse, collections, glob, gzip, json, os, re, sqlite3, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed
import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/05-recherche-ocr")
MODEL = ("eu.anthropic.claude-sonnet-5-5", 2.2, 11.0)
LOCK = threading.Lock()
PROMPT = """You are given the text of pages from one issue of the Journal Officiel of Mauritania (OCR; the page number precedes each page).
Find EVERY act (loi, ordonnance, décret, arrêté, décision, circulaire, communiqué, budget table…) on these pages that mentions the
Inspection Générale d'État (IGE) / المفتشية العامة للدولة, its Inspecteur Général / المفتش العام للدولة, its deputies or inspectors,
or décret 122-2005. Ignore look-alikes ("état civil", other inspections générales) unless they are in the same act as the IGE.
Return ONLY a JSON array; one object per act:
{"act_type": "...", "act_number": "as printed", "act_date": "as printed", "title": "title as printed", "language": "fr"|"ar",
 "pages": [page numbers], "ige_role": one of ["creation_organisation","powers_duties","control_of_a_fund_or_body","allowances_pay",
 "appointment","committee_seat","budget","reporting","incompatibility_or_declaration","other"],
 "ige_articles": [{"article": "number or null", "text": "the exact sentences that concern the IGE, copied verbatim"}],
 "summary": "one factual sentence in English: what this act says about the IGE",
 "amounts_or_numbers": ["every amount, number or date in the IGE sentences, copied exactly"],
 "doubt": "any OCR doubt on numbers/dates in these sentences, or null"}
Copy text exactly; never correct, complete or translate it. If nothing concerns the IGE, return [].

"""


def ledger_total():
    p = os.path.join(HERE, "ledger.jsonl")
    return sum(json.loads(l)["cost_usd"] for l in open(p)) if os.path.exists(p) else 0.0


def load_inputs():
    W = json.load(open(os.path.join(PROJ, "IGE-PAGES-OCR-CONFIRMED.json")))
    sol = {}
    for v in ("prio", "whole", "prod"):
        for f in glob.glob(os.path.join(HERE, "runs", v, "gpt-6.2-sol", "*.json")):
            r = json.load(open(f)); pg = r["page"]
            sol[(os.path.basename(pg["path"]), pg["page"])] = "".join(b.get("text", "") for b in r["response"]["output"]["message"]["content"])
    db = sqlite3.connect(f"file:{os.path.join(PROJ, 'data', 'index.sqlite')}?mode=ro", uri=True)
    native = {}
    want = {(w["file"], w["page"]) for w in W if w["kind"] == "fr_born_digital"}
    for fn, p, raw in db.execute("select file, page, raw from page where engine='pdf_native'"):
        if (fn, p) in want:
            native[(fn, p)] = raw.replace(" ⏎ ", "\n")
    issues = collections.defaultdict(list)
    for w in W:
        k = (w["file"], w["page"]); t = sol.get(k) or native.get(k)
        if t:
            issues[w["file"]].append((w["page"], t))
    return {fn: sorted(set(v)) for fn, v in issues.items()}


def run(client, fn, pages, stop):
    os.makedirs(os.path.join(HERE, "structured"), exist_ok=True)
    out = os.path.join(HERE, "structured", fn[:-4] + ".json")
    if os.path.exists(out):
        return fn, "exists", 0.0
    text = "".join(f"\n\n=== page {p} ===\n{re.sub(r'<[^>]+>', ' ', t)}" for p, t in pages)[:120000]
    worst = (len(text) / 2.5 * MODEL[1] + 16000 * MODEL[2]) / 1e6
    with LOCK:
        if ledger_total() + worst > stop:
            return fn, "STOP budget", 0.0
    req = dict(modelId=MODEL[0], messages=[{"role": "user", "content": [{"text": PROMPT + f"ISSUE: {fn}\n" + text}]}],
               inferenceConfig={"maxTokens": 16000})
    t0 = time.time()
    try:
        r = client.converse(**req)
    except (BotoCoreError, ClientError) as e:
        return fn, f"ERROR {type(e).__name__}: {str(e)[:200]}", 0.0
    u = r.get("usage", {})
    cost = (u.get("inputTokens", 0) * MODEL[1] + u.get("cacheWriteInputTokens", 0) * MODEL[1] * 1.25 + u.get("outputTokens", 0) * MODEL[2]) / 1e6
    ans = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
    m = re.search(r"\[.*\]", ans, re.S)
    try:
        acts = json.loads(m.group(0)) if m else []
    except Exception:
        acts = None
    r.pop("ResponseMetadata", None)
    rec = {"issue": fn, "pages": [p for p, _ in pages], "model_id": MODEL[0], "usage": u, "cost_usd": round(cost, 6),
           "latency_s": round(time.time() - t0, 1), "acts": acts, "parse_ok": acts is not None, "raw_response": r,
           "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    with LOCK:
        json.dump(rec, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
        with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"ts": rec["ts"], "variant": "struct", "model": "sonnet-5.5", "page": fn, "in": u.get("inputTokens"),
                                "out": u.get("outputTokens"), "cost_usd": rec["cost_usd"], "latency_s": rec["latency_s"],
                                "stop": r.get("stopReason")}) + "\n")
    return fn, f"ok acts={len(acts) if acts is not None else 'PARSE_ERROR'} in={u.get('inputTokens')} out={u.get('outputTokens')} ${cost:.4f}", cost


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stop-usd", type=float, required=True)
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    assert os.environ.get("SANAD_AWS") == "1", "run through ./sanad-run"
    issues = load_inputs(); items = sorted(issues.items())
    if a.limit:
        items = items[:a.limit]
    print(len(items), "issues,", sum(len(v) for _, v in items), "pages", flush=True)
    client = boto3.client("bedrock-runtime", region_name="eu-central-1",
                          config=Config(retries={"max_attempts": 1}, connect_timeout=20, read_timeout=600))
    with ThreadPoolExecutor(a.workers) as ex:
        for j in as_completed([ex.submit(run, client, fn, pages, a.stop_usd) for fn, pages in items]):
            fn, status, _ = j.result(); print(f"{fn:45s} {status}", flush=True)
    print(f"ledger total: ${ledger_total():.2f}")


if __name__ == "__main__":
    main()
