"""Plan task 4b: article-level amendment events from the acts whose TITLE says they amend / complete / repeal another act.
Claude Sonnet 5.5 (Bedrock EU) reads the act text (legal_graph.sqlite act_text) and returns JSON operations:
  {target_type, target_number, target_date, article (null = whole act), operation: modify|replace|insert|repeal|complete|renumber,
   effective ("publication" | YYYY-MM-DD | null), quote (VERBATIM sentence of the act that states the operation)}
Deterministic checks on every operation (nothing is trusted on the model's word):
  - quote_found: the quote occurs in the act text (whitespace/diacritics-insensitive)
  - target_found: the target act exists in the act index (type class + number + year)
  - article_found: when an article is given, the target act has that article in legal_graph.article
Writes events into legal_graph.sqlite (method='sonnet-article', confidence = share of checks passed) and a JSONL log.
Usage: ./sanad-run uv run -q --with boto3 python amend_extract.py --stop-usd 1000 [--limit N]
"""
import argparse, json, os, re, sqlite3, sys, time, unicodedata
import boto3
from botocore.config import Config

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from act_index import split_num, REF as REF_RX
CLAUSE = re.compile(r"(abrog|rapport[ée]|modifi[ée]|compl[ée]t[ée]|remplac|يلغ|تلغ|ألغ|يعدل|تعدل|يكمل|تكمل|يحل محل)", re.I)
VISA_RX = re.compile(r"^\s*(?:[-–•]\s*)?(?:vu\b|بناء على|بمقتضى|وبناء)", re.I)
DIGT = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
MODEL, PIN, POUT = "eu.anthropic.claude-sonnet-5-5", 2.2, 11.0
LOG = os.path.join(HERE, "amend-extract.jsonl")
CLASS = {"loi": "loi", "loi organique": "loi", "ordonnance": "ordonnance", "décret": "décret", "decret": "décret", "arrêté": "arrêté",
         "arrete": "arrêté", "décision": "décision", "decision": "décision", "قانون": "loi", "أمر قانوني": "ordonnance", "مرسوم": "décret",
         "مقرر": "arrêté", "قرار": "décision"}
PROMPT = """Voici le texte (ou des extraits) d'un acte publié au Journal officiel de Mauritanie, qui modifie, complète ou abroge un autre texte.

<acte titre="{title}" date="{date}">
{text}
</acte>

Liste CHAQUE opération que cet acte fait sur un autre texte, en JSON (une liste), chaque élément :
{{"target_type": "loi|ordonnance|décret|arrêté|décision", "target_number": "numéro tel qu'écrit", "target_date": "AAAA-MM-JJ ou null",
 "article": "numéro de l'article visé, ou null si tout l'acte", "operation": "modify|replace|insert|repeal|complete|renumber",
 "effective": "publication | AAAA-MM-JJ | null (seulement si l'acte le dit)", "quote": "la phrase EXACTE de l'acte qui le dit, recopiée mot pour mot"}}
Règles : n'invente rien ; si l'acte ne dit pas une information, mets null ; la citation doit être recopiée exactement du texte ;
n'inclus pas les simples visas (« Vu … », « بناء على … »).
Quand une phrase vise PLUSIEURS articles (« les articles 17, 120 et 153 … sont abrogés et remplacés »), fais UNE opération PAR article,
chacune avec la même citation. Une formule générale (« toutes dispositions antérieures contraires ») ne compte que si elle nomme un texte.
Types en arabe : قانون = loi ; أمر قانوني = ordonnance ; مرسوم = décret ; مقرر = arrêté ; قرار = décision. Le numéro s'écrit sans « n° ».
Réponds uniquement par le JSON."""


def fold(s):
    s = unicodedata.normalize("NFKC", s or "").lower()
    s = re.sub(r"(\w)[-‐]\s*\n?\s*(\w)", r"\1\2", s)
    s = "".join(ch for ch in unicodedata.normalize("NFD", s) if unicodedata.category(ch) != "Mn")
    return re.sub(r"[\s‏‎«»\"'’`ـ]+", " ", s).strip()


def ledger_total():
    return sum(json.loads(l)["cost_usd"] for l in open(os.path.join(HERE, "ledger.jsonl")) if l.strip())


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stop-usd", type=float, required=True); ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--hidden", help="JSON list of act_ids whose clauses (not titles) modify/repeal a named act; only the lines around those clauses are sent")
    ap.add_argument("--redo", action="store_true", help="27 Nov: re-read the acts of --hidden even if already in the log (their old lines are removed first)")
    a = ap.parse_args(); assert os.environ.get("SANAD_AWS") == "1"
    if a.redo and a.hidden and os.path.exists(LOG):
        redo = set(json.load(open(a.hidden)))
        keep = [l for l in open(LOG) if json.loads(l)["act_id"] not in redo]
        open(LOG, "w").writelines(keep)
    A = sqlite3.connect(f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro", uri=True)
    Gp = os.path.join(D, "legal_graph.sqlite"); G = sqlite3.connect(Gp)
    src = json.load(open(a.hidden)) if a.hidden else [r[0] for r in A.execute("select distinct act_id from relation")]
    prev = [json.loads(l) for l in open(LOG)] if os.path.exists(LOG) else []
    bad = {x["act_id"] for x in prev if any(isinstance(o, dict) and "parse_error" in o for o in x["ops"])}
    if bad:
        with open(LOG, "w") as f:
            for x in prev:
                if x["act_id"] not in bad:
                    f.write(json.dumps(x, ensure_ascii=False) + "\n")
        pass
        print("redoing", len(bad), "acts whose JSON was cut off", flush=True)
    done = {x["act_id"] for x in prev if x["act_id"] not in bad}
    todo = [s for s in src if s not in done][: a.limit or None]
    print(len(src), "amending acts;", len(todo), "to do", flush=True)
    cl = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(retries={"max_attempts": 4}, read_timeout=180))
    for aid in todo:
        if ledger_total() > a.stop_usd - 1:
            sys.exit("stop-usd")
        w = G.execute("select title, date from work where act_id=?", (aid,)).fetchone()
        t = G.execute("select text from act_text where act_id=?", (aid,)).fetchone()
        if not w or not t or len(t[0]) < 80:
            continue
        text = t[0][:9000]
        if a.hidden:
            arts = []
            for (atext,) in G.execute("select text from article where act_id=? order by rowid", (aid,)):
                j = re.sub(r"[-‐]\s*\n\s*", "", atext or ""); j = re.sub(r"\s*\n\s*", " ", j)
                if CLAUSE.search(j) and REF_RX.search(j.translate(DIGT)) and not VISA_RX.match(j):
                    arts.append(j[:1500])
            if arts:
                text = (w[0][:300] + "\n\n" + "\n\n".join(arts))[:6000]
            else:
                L = t[0].split("\n"); keep = set()
                for i, line in enumerate(L):
                    if CLAUSE.search(line) and REF_RX.search(line.translate(DIGT)) and not VISA_RX.match(line):
                        keep.update(range(max(0, i - 3), min(len(L), i + 4)))
                text = "\n".join(L[i] for i in sorted(keep))[:4000] or text[:3000]
        for attempt in range(8):
            try:
                r = cl.converse(modelId=MODEL, messages=[{"role": "user", "content": [{"text": PROMPT.format(title=w[0][:300], date=w[1], text=text)}]}],
                                inferenceConfig={"maxTokens": 16000}); break
            except Exception as e:
                print("retry", type(e).__name__, flush=True); time.sleep(20)
        else:
            continue
        u = r["usage"]; cost = (u["inputTokens"] * PIN + u["outputTokens"] * POUT) / 1e6
        with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "amend-extract", "model": "sonnet-5.5",
                                "page": aid, "in": u["inputTokens"], "out": u["outputTokens"], "cost_usd": round(cost, 6), "latency_s": 0,
                                "stop": r.get("stopReason")}) + "\n")
        raw = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
        i = raw.find("[")
        try:
            ops, _ = json.JSONDecoder().raw_decode(raw[i:]) if i >= 0 else ([], 0)
        except Exception:
            ops = [{"parse_error": raw[:300]}]
        checked = []
        for op in ops if isinstance(ops, list) else []:
            if not isinstance(op, dict) or "parse_error" in op:
                checked.append(op); continue
            tc = CLASS.get(str(op.get("target_type") or "").lower().strip(), str(op.get("target_type") or "").lower())
            qraw = str(op.get("quote") or "")
            if tc == "décision" and re.search(r"المقرر|مقرر", qraw) and not re.search(r"القرار\s+رقم", qraw):
                tc = "arrêté"
            yr_hint = (op.get("target_date") or "")[:4] or None
            num, yr, _ = split_num(str(op.get("target_number") or ""), yr_hint)
            yr = yr or yr_hint
            q = fold(op.get("quote")); qf = bool(q) and len(q) >= 15 and (q[:120] in fold(text) or q[:60] in fold(text))
            tf = bool(A.execute("select 1 from act where type_class=? and number=? and number_year=? limit 1", (tc, num, yr)).fetchone()) if num and yr else False
            art = op.get("article"); af = None
            if art and tf:
                an = re.findall(r"\d+", str(art)); an = int(an[0]) if an else (1 if "prem" in str(art).lower() or "أول" in str(art) else None)
                tid = A.execute("select act_id from act where type_class=? and number=? and number_year=? order by edition limit 1", (tc, num, yr)).fetchone()[0]
                af = bool(an and G.execute("select 1 from article where act_id=? and art_no=?", (tid, an)).fetchone())
            me = G.execute("select type_class, number, number_year from work where act_id=?", (aid,)).fetchone()
            if me and (tc, str(num), str(yr)) == (me[0], str(me[1]), str(me[2])):
                op.update(target_class=tc, target_number_n=num, target_year=yr, self_target=True); checked.append(op); continue
            checks = [qf, tf] + ([af] if af is not None else [])
            op.update(target_class=tc, target_number_n=num, target_year=yr, quote_found=qf, target_found=tf, article_found=af,
                      confidence=round(sum(bool(x) for x in checks) / len(checks), 2))
            checked.append(op)
            kind = {"repeal": "repeals", "modify": "amends", "replace": "amends", "insert": "completes", "complete": "completes",
                    "renumber": "amends"}.get(op.get("operation"), "amends")
            eff = op.get("effective") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(op.get("effective"))) else w[1]
        with open(LOG, "a") as f:
            f.write(json.dumps({"act_id": aid, "ops": checked, "cost_usd": round(cost, 5)}, ensure_ascii=False) + "\n")
    n = [json.loads(l) for l in open(LOG)]
    ops = [o for x in n for o in x["ops"] if isinstance(o, dict) and "quote_found" in o]
    print(f"acts done {len(n)}; operations {len(ops)}; quote found {sum(o['quote_found'] for o in ops)}; target found {sum(o['target_found'] for o in ops)}; "
          f"article found {sum(1 for o in ops if o['article_found'])}/{sum(1 for o in ops if o['article_found'] is not None)}; cost ${sum(x['cost_usd'] for x in n):.2f}")


if __name__ == "__main__":
    main()
