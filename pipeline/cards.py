"""Knowledge cards ("fiches") for legal texts: one structured, CHECKED summary per act, written by an LLM from the act's own text.
Design (24 Nov; patterns: structured extraction with a fixed schema, doc2query-style "questions this text answers" to improve
retrieval, deterministic grounding checks; nothing is trusted without the check):
  writer  : Bedrock model reads the act text (+ its article list) and returns the JSON schema below, nothing else;
  checker : every number, article number and act number in the card must occur in the act text; otherwise the card is
            kept but marked check_failed with the offending items (never silently fixed);
  ledger  : every call logged (variant 'cards').
Output: cards/<model>/<act_id>.json
Usage: ./sanad-run uv run -q --with boto3 python cards.py --acts ids.txt --model haiku-5.5 --stop-usd 1200 [--lg path] [--workers 6]
"""
import argparse, concurrent.futures as cf, json, os, re, sqlite3, sys, time
import boto3
from botocore.config import Config

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
M = json.load(open(os.path.join(HERE, "models.json")))
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

SYSTEM = """You write a factual knowledge card about ONE Mauritanian legal text (Journal officiel), for a search and answer system.
Rules:
- Use ONLY the text given. Never add facts from memory. If something is not in the text, use null or [].
- Copy numbers (amounts, durations, ages, percentages, article numbers, act numbers) exactly as written in the text.
- Every rule you list must name the article it comes from (as written: "Article 12", "المادة 12", "premier").
- Write summary_ar in Arabic and summary_fr in French, 2-4 plain sentences each, whatever the language of the text.
- questions: 4-6 questions a citizen, official or jurist could ask that THIS text answers, half in Arabic, half in French,
  in everyday words (not legal jargon), each with the article that answers it.
- If the text you received was cut (it says "[... texte coupé"), set "truncated": true and say in both summaries that the
  card covers only the parts shown.
- Unclear or damaged numbers: copy them exactly as written and add "(illisible)". Never rebuild, guess or reorder digits.
- Field meanings: "deadlines" = time limits for doing something (not mandate lengths, ages or durations of a state);
  "penalties" = sanctions (prison, fines, disciplinary); "authority" = the body that must apply or implement the text
  (not the closing "chargé de l'exécution" formula unless nothing else is said); "numbers" = only numbers of that article.
- "kind": loi de finances (initiale/rectificative) or budget → "budget"; nomination, promotion, naturalisation, named person →
  "individual"; ratification or authorising ratification/approval of an agreement or loan → "ratification"; creation or
  organisation of a body/service → "organisational"; general rules for everyone → "normative".
- "effect": "abroge et remplace" / "يلغي ويحل محل" → "replaces"; "abroge toutes dispositions contraires" → "repeals_contrary";
  express repeal of a named act → "repeals"; changes named articles → "amends" (give the articles); adds articles → "completes".
- Terms: إعارة = mise à disposition; انتداب = détachement; الاستيداع = mise en disponibilité; التطليق = divorce judiciaire;
  الخلع = khol'; الرشد = majorité; النفقة = pension alimentaire (nafaqa); العدة = délai de viduité (idda).
Return ONLY one JSON object with exactly these keys:
{"truncated": true | false,
 "kind": "normative" | "individual" | "budget" | "ratification" | "organisational" | "other",
 "subjects": [up to 4 short subject words in French, e.g. "travail", "fiscalité", "marchés publics", "état civil"],
 "summary_ar": "...", "summary_fr": "...",
 "applies_to": "who or what it applies to (French, one phrase)",
 "key_rules": [{"article": "...", "rule_fr": "one sentence", "numbers": ["exact numbers from that article"]}],  (max 8)
 "deadlines": [{"article": "...", "text": "..."}], "penalties": [{"article": "...", "text": "..."}],
 "entry_into_force": {"article": "...", "text": "..."} or null,
 "changes_other_acts": [{"act": "as written, e.g. loi n° 2004-017", "effect": "amends|completes|repeals|repeals_contrary|replaces", "article": "..."}],
 "authority": "who must apply / implement it (as written) or null",
 "questions": [{"q": "...", "lang": "ar|fr", "article": "..."}],
 "keywords_ar": [up to 8], "keywords_fr": [up to 8]}"""


def client():
    return boto3.session.Session().client("bedrock-runtime", region_name="eu-central-1",
                                          config=Config(read_timeout=180, retries={"max_attempts": 2, "mode": "standard"}))


def ledger_total():
    return sum(json.loads(l)["cost_usd"] for l in open(os.path.join(HERE, "ledger.jsonl")) if l.strip())


def act_input(L, aid, max_chars=20000):
    w = L.execute("select type_class, number, number_year, date, title, edition, file, page from work where act_id=?", (aid,)).fetchone()
    t = (L.execute("select text from act_text where act_id=?", (aid,)).fetchone() or [""])[0] or ""
    arts = [r[0] for r in L.execute("select coalesce(label, art_no) from article where act_id=? order by rowid", (aid,))]
    head = f"{w[0]} n° {w[1]}-{w[2]} du {w[3]} ({'édition arabe' if w[5] == 'ar' else 'édition française'}, {w[6]} p.{w[7]})\nTitre: {w[4]}\n"
    tail = 4000
    body = t if len(t) <= max_chars + tail else (t[:max_chars] + f"\n[... texte coupé: {len(t) - max_chars - tail} caractères omis ici. Articles du texte complet: "
                                                + "; ".join(str(a) for a in arts[:400]) + "]\n[... fin du texte:]\n" + t[-tail:])
    return head + "\n" + body, t, arts


def nums(s):
    s = re.sub(r"(?<=\d)[\s  .](?=\d{3}(?!\d))", "", (s or "").translate(DIG))
    return set(re.findall(r"\d+", s))


ARTREF = re.compile(r"(premier|1\s*er|الأولى|الاولى|\d{1,4})", re.I)
REPEAL = re.compile(r"(abrog\w*|remplac\w*|modifi\w*|complét\w*|تلغى|يلغي|ألغي|يعدل|تعدل|يكمل)[^.\n]{0,160}?((?:19|20)\d{2}\s*[-–/]\s*\d{1,4}|\d{1,4}\s*[-–/]\s*(?:19|20)\d{2})", re.I)


def art_key(ref):
    """'Article 14 alinéa 3' -> '14'; 'Article premier' -> '1'; 'المادة الأولى' -> '1' (first number only)."""
    m = ARTREF.search((ref or "").translate(DIG))
    if not m:
        return None
    g = m.group(1).lower()
    return "1" if not g.isdigit() else str(int(g))


def check(card, text, arts, art_text=None, title=""):
    """Grounding checks; every flag is evidence for a human or a second model, never an automatic correction."""
    tx = nums(text); bad = []
    art_text = art_text or {}
    for r in card.get("key_rules", []) + card.get("deadlines", []) + card.get("penalties", []):
        k = art_key(r.get("article")); src = art_text.get(k)
        found = nums(src) if src else tx
        for field in ("rule_fr", "text"):
            for n in nums(r.get(field) or ""):
                if len(n) >= 2 and n not in found and n not in tx:
                    bad.append(f"number {n} not in the text ({r.get('article')})")
                elif len(n) >= 2 and src and n not in found:
                    bad.append(f"number {n} not in {r.get('article')} (found elsewhere in the act)")
        for n in r.get("numbers") or []:
            for x in nums(str(n)):
                if len(x) >= 2 and x not in tx:
                    bad.append(f"number {x} not in the text ({r.get('article')})")
    for key in ("summary_fr", "summary_ar", "applies_to"):
        for n in nums(card.get(key) or ""):
            if len(n) >= 2 and n not in tx:
                bad.append(f"{key}: number {n} not in the text")
    keys = {k for k in (art_key(str(a)) for a in arts) if k} | {"1"}
    for r in card.get("key_rules", []) + card.get("questions", []):
        k = art_key(r.get("article"))
        if k and k not in keys and k not in tx:
            bad.append(f"article {r.get('article')} not in the act")
    found_acts = {re.sub(r"\D", "", m.group(2)) for m in REPEAL.finditer(text.translate(DIG))}
    card_acts = {re.sub(r"\D", "", (c.get("act") or "").translate(DIG)) for c in card.get("changes_other_acts", [])}
    miss = [a for a in found_acts if not any(a and (a in c or c in a) for c in card_acts if c)]
    if miss:
        bad.append(f"text changes acts not in changes_other_acts: {sorted(miss)[:5]}")
    tl = (title or "").lower()
    want = "budget" if re.search(r"loi\s+de\s+finances|قانون\s+المالية", tl) else "individual" if re.search(r"nomination|تعيين|naturalis|تجنس", tl) else None
    if want and card.get("kind") != want:
        bad.append(f"kind {card.get('kind')} but the title says {want}")
    if "[... texte coupé" in text and not card.get("truncated"):
        bad.append("truncated text but truncated=false")
    if re.search(r"\bpuni|يعاقب", text) and not card.get("penalties"):
        bad.append("text has penalties (puni/يعاقب) but penalties is empty")
    q = card.get("questions") or []
    if not (4 <= len(q) <= 6) or len(card.get("key_rules") or []) > 8:
        bad.append("schema: questions not 4-6 or more than 8 rules")
    return sorted(set(bad))


def one(c, L, aid, model, outdir):
    fp = os.path.join(outdir, aid.replace(":", "_") + ".json")
    if os.path.exists(fp):
        return None
    inp, text, arts = act_input(L, aid)
    mid, pin, pout = M[model]["id"], M[model]["in"], M[model]["out"]
    t0 = time.time()
    sysblk = [{"text": SYSTEM}] + ([{"cachePoint": {"type": "default"}}] if "anthropic" in mid else [])
    r = c.converse(modelId=mid, system=sysblk, messages=[{"role": "user", "content": [{"text": inp}]}],
                   inferenceConfig={"maxTokens": 6000})
    u = r["usage"]
    cost = (u["inputTokens"] * pin + u.get("cacheReadInputTokens", 0) * pin * 0.1 + u.get("cacheWriteInputTokens", 0) * pin * 1.25 + u["outputTokens"] * pout) / 1e6
    raw = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
    with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "cards", "model": model, "page": aid,
                            "in": u["inputTokens"], "out": u["outputTokens"], "cache_read": u.get("cacheReadInputTokens", 0), "cache_write": u.get("cacheWriteInputTokens", 0), "cost_usd": round(cost, 6),
                            "latency_s": round(time.time() - t0, 1), "stop": r.get("stopReason")}) + "\n")
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        card = json.loads(m.group(0)) if m else None
    except json.JSONDecodeError:
        card = None
    out = {"act_id": aid, "model": model, "stop": r.get("stopReason"), "cost_usd": round(cost, 6), "card": card,
           "parse_error": card is None, "raw": raw if card is None else None}
    if card:
        at = {}
        for no, atx in L.execute("select art_no, text from article where act_id=?", (aid,)):
            at.setdefault(str(no), atx)
        title = (L.execute("select title from work where act_id=?", (aid,)).fetchone() or [""])[0]
        out["check_failed"] = check(card, inp, arts, at, title)
    json.dump(out, open(fp, "w"), ensure_ascii=False, indent=1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--acts", required=True); ap.add_argument("--model", default="haiku-5.5"); ap.add_argument("--stop-usd", type=float, required=True)
    ap.add_argument("--lg", default=os.path.join(D, "legal_graph.sqlite")); ap.add_argument("--workers", type=int, default=6); ap.add_argument("--tag", default="")
    a = ap.parse_args()
    ids = [l.strip() for l in open(a.acts) if l.strip()]
    ap2 = a
    outdir = os.path.join(HERE, "cards", a.model + (("-" + a.tag) if a.tag else "")); os.makedirs(outdir, exist_ok=True)
    c = client()
    def job(aid):
        if ledger_total() >= a.stop_usd:
            return "STOP"
        L = sqlite3.connect(f"file:{a.lg}?mode=ro", uri=True)
        for attempt in range(3):
            try:
                return one(c, L, aid, a.model, outdir)
            except Exception as e:
                if "ExpiredToken" in str(e):
                    return "EXPIRED"
                time.sleep(10 * (attempt + 1))
        return "ERR"
    n = ok = bad = 0
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for res in ex.map(job, ids):
            n += 1
            if res in ("STOP", "EXPIRED"):
                print(res, flush=True); break
            if isinstance(res, dict):
                ok += not res["parse_error"] and not res.get("check_failed"); bad += bool(res.get("check_failed")) or res["parse_error"]
            if n % 200 == 0:
                print(f"{n}/{len(ids)} clean {ok} flagged {bad} ledger ${ledger_total():.2f}", flush=True)
    print(f"done {n}: clean {ok}, flagged {bad}; ledger ${ledger_total():.2f}")


if __name__ == "__main__":
    main()
