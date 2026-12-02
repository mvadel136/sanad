"""Knowledge cards for the NEW public sources in sources.sqlite (plan step A3): Constitutional Council decisions/opinions,
Supreme Court decisions and headnotes, Council of Ministers communiqués, constitutions. Same method as cards.py (Sonnet 5.5
writer, prompt caching, ledger), a schema adapted to decisions and communiqués. Long documents: first 20,000 + last 4,000 chars.
Not carded: Supreme Court journals, finance laws, Cour des comptes reports (too long for one card; their pages stay searchable).
Output: cards/sources-<model>/<doc_id>.json
Usage: ./sanad-run uv run -q --with boto3 python cards_sources.py --model sonnet-5.5 --stop-usd 2300 [--workers 8]
"""
import argparse, concurrent.futures as cf, json, os, re, sqlite3, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
import cards

SRC = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte/sources.sqlite")
KEEP = {("conseil-constitutionnel.mr", "decision"), ("conseil-constitutionnel.mr", "opinion"), ("coursupreme.mr", "decision"),
        ("coursupreme.mr", "headnote"), ("primature.gov.mr", "communique"), ("presidence.mr", "constitution"),
        ("primature.gov.mr", "constitution"), ("conseil-constitutionnel.mr", "constitution")}

SYSTEM = """You write a factual knowledge card about ONE Mauritanian public document (a Constitutional Council decision or
opinion, a Supreme Court decision or headnote, a Council of Ministers communiqué, or a constitution), for a legal search system.
Rules:
- Use ONLY the text given. Never add facts from memory. Unknown = null or [].
- Copy numbers, dates, act numbers and article numbers exactly as written. Unclear numbers: copy them and add "(illisible)".
- summary_ar in Arabic and summary_fr in French, 2-4 plain sentences each, whatever the language of the document.
- acts_mentioned: every law, ordinance, decree or code the document names, with its role: "examined" (a law reviewed by the
  Constitutional Council), "applied" (articles a court applied), "adopted" (a draft adopted in the Council of Ministers),
  "declared_unconstitutional", "cited".
- outcome: for a Constitutional Council decision: "conforme" | "non_conforme" | "partiellement_conforme" | "irrecevable" |
  "other" (as stated); for a court decision: the ruling in one phrase (e.g. "rejet du pourvoi", "cassation"); else null.
- If the text was cut (it says "[... texte coupé"), set "truncated": true and say so in both summaries.
- questions: 3-5 natural questions this document answers (half Arabic, half French), each with the part that answers it.
Return ONLY one JSON object with exactly these keys:
{"truncated": true|false, "doc_kind": "constitutional_decision"|"constitutional_opinion"|"court_decision"|"court_headnote"|"communique"|"constitution"|"other",
 "date": "as written or null", "number": "decision/communiqué number as written or null",
 "summary_ar": "...", "summary_fr": "...", "outcome": "..." or null,
 "acts_mentioned": [{"act": "as written", "role": "...", "articles": ["as written"]}],
 "key_points": [{"point_fr": "one sentence", "where": "article/paragraph/part"}],  (max 8)
 "questions": [{"q": "...", "lang": "ar|fr", "where": "..."}], "keywords_ar": [up to 8], "keywords_fr": [up to 8]}"""


def doc_text(S, did, head=20000, tail=4000):
    t = "\n".join(x[0] or "" for x in S.execute("select text from page where doc_id=? and text_source!='missing' order by page", (did,)))
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t if len(t) <= head + tail else t[:head] + f"\n[... texte coupé: {len(t) - head - tail} caractères omis]\n" + t[-tail:]


def one(c, S, row, model, outdir):
    did, source, typ, lang, date, title = row
    fp = os.path.join(outdir, f"{did}.json")
    if os.path.exists(fp):
        return None
    body = doc_text(S, did)
    if len(body.strip()) < 200:
        return None
    inp = f"Source: {source} ({typ}), langue: {lang}, date: {date}\nTitre: {title}\n\n{body}"
    mid, pin, pout = cards.M[model]["id"], cards.M[model]["in"], cards.M[model]["out"]
    t0 = time.time()
    r = c.converse(modelId=mid, system=[{"text": SYSTEM}, {"cachePoint": {"type": "default"}}],
                   messages=[{"role": "user", "content": [{"text": inp}]}], inferenceConfig={"maxTokens": 6000})
    u = r["usage"]
    cost = (u["inputTokens"] * pin + u.get("cacheReadInputTokens", 0) * pin * 0.1 + u.get("cacheWriteInputTokens", 0) * pin * 1.25 + u["outputTokens"] * pout) / 1e6
    raw = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
    with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "cards-sources", "model": model, "page": f"src-doc-{did}",
                            "in": u["inputTokens"], "out": u["outputTokens"], "cache_read": u.get("cacheReadInputTokens", 0),
                            "cost_usd": round(cost, 6), "latency_s": round(time.time() - t0, 1), "stop": r.get("stopReason")}) + "\n")
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        card = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        card = None
    out = {"doc_id": did, "source": source, "type": typ, "lang": lang, "date": date, "title": title, "model": model,
           "stop": r.get("stopReason"), "cost_usd": round(cost, 6), "card": card, "parse_error": card is None, "raw": raw if card is None else None}
    json.dump(out, open(fp, "w"), ensure_ascii=False, indent=1)
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--model", default="sonnet-5.5"); ap.add_argument("--stop-usd", type=float, required=True)
    ap.add_argument("--workers", type=int, default=8); ap.add_argument("--limit", type=int, default=0); a = ap.parse_args()
    S = sqlite3.connect(f"file:{SRC}?mode=ro", uri=True, check_same_thread=False)
    rows = [r for r in S.execute("select doc_id, source, type, lang, date, title from doc where searchable_pages > 0") if (r[1], r[2]) in KEEP]
    if a.limit:
        rows = rows[:a.limit]
    outdir = os.path.join(HERE, "cards", f"sources-{a.model}"); os.makedirs(outdir, exist_ok=True)
    c = cards.client(); n = ok = err = 0
    TL = threading.local()

    def job(row):
        if cards.ledger_total() >= a.stop_usd:
            return "STOP"
        if not hasattr(TL, "S"):
            TL.S = sqlite3.connect(f"file:{SRC}?mode=ro", uri=True)
        for attempt in range(3):
            try:
                return one(c, TL.S, row, a.model, outdir)
            except Exception as e:
                if "ExpiredToken" in str(e):
                    return "EXPIRED"
                time.sleep(10 * (attempt + 1))
        return "ERR"
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for res in ex.map(job, rows):
            n += 1
            if res in ("STOP", "EXPIRED"):
                print(res); break
            if isinstance(res, dict):
                ok += not res["parse_error"]
            elif res == "ERR":
                err += 1
    print(f"done {n} of {len(rows)} documents: cards {ok}, errors {err}; ledger ${cards.ledger_total():.2f}")


if __name__ == "__main__":
    main()
