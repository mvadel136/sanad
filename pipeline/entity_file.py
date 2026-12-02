"""Entity file for an inspection: every Gazette act that concerns one entity, in date order, with its pages (owner's plan, phase 3).
Usage: ./sanad-run uv run -q --with boto3 python entity_file.py --entity PANPA --name "Port autonome de Nouakchott (PANPA)" --stop-usd 1200
Input: hits from 05-recherche-ocr/entites/hits-*.tsv (tolerant search, free). Page text = new OCR (GPT-6.2 Sol, any run) if it
exists, else the index text (born-digital layer or old OCR). Sonnet 5.5 lists the acts on each page that concern the entity
(JSON, with a verbatim quote); results are cached per page (never redone) and costs go to ledger.jsonl.
Output: ige-detachement/projet-E-agent-juridique/07-archive-ige/entity-files/<entity>.md + .json
"""
import argparse, csv, glob, json, os, re, sqlite3, threading, time
from concurrent.futures import ThreadPoolExecutor
import boto3
from botocore.config import Config

HERE = os.path.dirname(os.path.abspath(__file__))
E = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique")
S = os.path.join(E, "05-recherche-ocr")
MODEL, PIN, POUT = "eu.anthropic.claude-sonnet-5-5", 2.2, 11.0
LOCK = threading.Lock()
PROMPT = """Texte d'une page du Journal officiel de Mauritanie ({where}). Entité recherchée : {name}.
Liste en JSON les actes publiés sur cette page (loi, ordonnance, décret, arrêté, décision, avis, convention, etc.) qui concernent
cette entité. Pour chacun : {{"type": ..., "numero": ... ou null, "date": "AAAA-MM-JJ" ou null, "titre": "intitulé court",
"role": une valeur parmi creation_organisation, nomination, budget_finances, controle_audit, marche_convention, foncier,
personnel, mention, autre, "ce_que_dit": "≤ 25 mots en français", "citation": "extrait exact ≤ 30 mots de la page contenant le nom
de l'entité"}}. "mention" = l'entité est seulement citée en passant. Ne devine rien : un numéro ou une date illisible = null.
Si aucun acte ne concerne l'entité, réponds []. Réponds uniquement par le JSON.

TEXTE :
{text}"""


def ledger_total():
    return sum(json.loads(l)["cost_usd"] for l in open(os.path.join(HERE, "ledger.jsonl")) if l.strip())


def page_texts(keys):
    """(file, page) -> (source, text). New OCR first."""
    want = set(keys); out = {}
    for f in glob.glob(os.path.join(HERE, "runs", "*", "gpt-6.2-sol", "*.json")):
        try:
            r = json.load(open(f))
        except Exception:
            continue
        pg = r["page"]
        k = (os.path.basename(pg.get("path", "")), pg.get("page"))
        if k in want and not pg.get("image"):
            out[k] = ("gpt-6.2-sol", "".join(b.get("text", "") for b in r["response"]["output"]["message"]["content"]))
    for ix in ("index-gptsol.sqlite", "index.sqlite"):
        c = sqlite3.connect(f"file:{os.path.join(S, 'data', ix)}?mode=ro", uri=True)
        for fn, p, eng, raw in c.execute("select file, page, engine, raw from page"):
            if (fn, p) in want and (fn, p) not in out:
                out[(fn, p)] = (eng, raw.replace(" ⏎ ", "\n"))
    return out


def parse(ans):
    """First JSON value in the answer (list, or object wrapping a list); trailing notes are ignored."""
    dec = json.JSONDecoder()
    for i, ch in enumerate(ans):
        if ch in "[{":
            try:
                v, _ = dec.raw_decode(ans[i:])
            except ValueError:
                continue
            if isinstance(v, dict):
                v = next((x for x in v.values() if isinstance(x, list)), [v])
            return v if isinstance(v, list) else []
    return [{"parse_error": ans[:2000]}]


def ask(client, prompt):
    last = RuntimeError("no attempt")
    for _ in range(30):
        try:
            return client.converse(modelId=MODEL, messages=[{"role": "user", "content": [{"text": prompt}]}],
                                   inferenceConfig={"maxTokens": 3000})
        except Exception as e:
            if "ExpiredToken" in str(e):
                raise
            last = e; time.sleep(60)
    raise last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entity", required=True); ap.add_argument("--name", required=True); ap.add_argument("--stop-usd", type=float, required=True)
    ap.add_argument("--assemble-only", action="store_true")
    a = ap.parse_args()
    hits = {}
    for f in glob.glob(os.path.join(S, "entites", "hits-*.tsv")):
        for r in csv.DictReader(open(f, encoding="utf-8"), delimiter="\t"):
            if r["term"].split("-")[0] == a.entity:
                hits[(r["file"], int(r["page"]))] = r
    if a.assemble_only:
        return assemble(a, os.path.join(S, "entites", "extract", a.entity), hits)
    texts = page_texts(hits)
    cache = os.path.join(S, "entites", "extract", a.entity); os.makedirs(cache, exist_ok=True)
    client = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(retries={"max_attempts": 2}, read_timeout=180))

    def one(k):
        out = os.path.join(cache, f"{k[0][:-4]}-p{k[1]}.json")
        src, text = texts.get(k, ("none", ""))
        if os.path.exists(out) and not (src == "gpt-6.2-sol" and json.load(open(out))["text_source"] != src):
            return
        if len(text.strip()) < 30:
            return
        h = hits[k]
        where = f"JO n° {h['issue']} ({h['year']}), édition {'arabe' if h['lang'] == 'ar' else 'française'}, page PDF {k[1]}, texte: {src}"
        with LOCK:
            if ledger_total() > a.stop_usd - 1:
                return
        r = ask(client, PROMPT.format(where=where, name=a.name, text=text[:24000]))
        u = r["usage"]; cost = (u["inputTokens"] * PIN + u["outputTokens"] * POUT) / 1e6
        ans = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
        acts = parse(ans)
        with LOCK:
            json.dump({"file": k[0], "page": k[1], "text_source": src, "where": where, "acts": acts, "cost_usd": cost},
                      open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
                f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "entity", "model": "sonnet-5.5",
                                    "page": f"{a.entity}:{k[0]}:p{k[1]}", "in": u["inputTokens"], "out": u["outputTokens"],
                                    "cost_usd": round(cost, 6), "latency_s": 0, "stop": r.get("stopReason")}) + "\n")

    with ThreadPoolExecutor(6) as ex:
        list(ex.map(one, sorted(hits)))
    assemble(a, cache, hits)


def norm_num(x, yr=""):
    """Act number without its year part, in either order: 126-90, 90-126 and 126-1990 all give '126' when the act is from 1990."""
    s = re.sub(r"\s+", "", str(x or "")).lower().replace("–", "-")
    parts = [g for g in re.split(r"[-/]", s) if g]
    if yr and len(parts) > 1:
        rest = [g for g in parts if g not in (yr, yr[2:])]
        if len(rest) == len(parts) - 1:
            parts = rest
    return "-".join(g.lstrip("0") or "0" for g in parts)


def assemble(a, cache, hits):
    acts = {}
    for f in sorted(glob.glob(os.path.join(cache, "*.json"))):
        d = json.load(open(f, encoding="utf-8"))
        h = hits.get((d["file"], d["page"]), {})
        for x in d["acts"]:
            if not isinstance(x, dict) or "parse_error" in x:
                continue
            yr = (x.get("date") or "")[:4] or h.get("year", "")
            key = (norm_num(x.get("numero"), yr), yr, str(x.get("type") or "").lower().startswith(("décret", "decret", "loi", "ordonnance"))) if x.get("numero") else (d["file"], d["page"], x.get("titre"))
            src = {"doc": d["file"], "page": d["page"], "issue": h.get("issue"), "year": h.get("year"), "lang": h.get("lang"), "text_source": d["text_source"]}
            if key in acts:
                acts[key]["sources"].append(src)
            else:
                acts[key] = dict(x, sources=[src])
    L = sorted(acts.values(), key=lambda x: (x.get("date") or x["sources"][0].get("year") or "9999", str(x.get("numero"))))
    od = os.path.join(E, "07-archive-ige", "entity-files"); os.makedirs(od, exist_ok=True)
    json.dump(L, open(os.path.join(od, f"{a.entity}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    def when(x):
        s0 = x["sources"][0]; m = re.search(r"(20\d\d-\d\d-\d\d)", s0["doc"])
        return x.get("date") or (f"({s0['year']})" if str(s0.get("year")) not in ("", "None") else (m.group(1) if m else "?"))
    budget = [x for x in L if x.get("role") == "budget_finances" and not x.get("numero")]
    ment = [x for x in L if x.get("role") == "mention"]
    main_ = [x for x in L if x not in budget and x not in ment]
    good = lambda s: s["text_source"] in ("gpt-6.2-sol", "pdf_native", "opus-5.5")
    lab = lambda s: (f"JO {s['issue']} ({s['year']}) p.{s['page']} {s['lang']}" if s.get("issue") and s["doc"].startswith("mauritanie-jo")
                     else f"{'communiqué du Conseil des ministres ' if s['doc'].startswith('cdm-') else 'document '}{s['doc'][:-4]} p.{s['page']}")
    srcs = lambda x: "; ".join(lab(s) for s in x["sources"][:4])
    rel = lambda x: "fiable" if any(good(s) for s in x["sources"]) else "ancienne OCR"
    with open(os.path.join(od, f"{a.entity}.md"), "w", encoding="utf-8") as o:
        o.write(f"# Dossier d'entité : {a.name}\n\nTous les actes du Journal officiel (1959-2026, corpus LexMR) qui concernent l'entité, "
                f"par date. Construit le {time.strftime('%d/%m/%Y')} par recherche tolérante (FR + AR) puis lecture de chaque page par "
                f"Claude Sonnet 5.5. **À vérifier sur la page avant de citer** : « fiable » = nouvelle OCR ou texte d'origine ; "
                f"« ancienne OCR » = chiffres douteux. Une date entre parenthèses = année du Journal officiel (date de l'acte non lue).\n\n"
                f"{len(main_)} actes, {len(budget)} lignes budgétaires, {len(ment)} simples mentions ; {len(hits)} pages trouvées.\n\n")
        o.write("## 1. Actes\n\n| Date | Acte | Rôle | Ce que dit l'acte | Pages (JO, page PDF, langue) | Texte |\n|---|---|---|---|---|---|\n")
        for x in main_:
            o.write(f"| {when(x)} | {x.get('type', '')} {x.get('numero') or ''} | {x.get('role', '')} | {str(x.get('ce_que_dit', '')).replace('|', '/')} | {srcs(x)} | {rel(x)} |\n")
        o.write("\n## 2. Lignes budgétaires (lois de finances et annexes)\n\n| Année du JO | Ce que dit la ligne | Pages | Texte |\n|---|---|---|---|\n")
        for x in budget:
            o.write(f"| {x['sources'][0].get('year')} | {str(x.get('ce_que_dit', '')).replace('|', '/')} | {srcs(x)} | {rel(x)} |\n")
        o.write(f"\n## 3. Simples mentions ({len(ment)})\n\n")
        for x in ment:
            o.write(f"- {when(x)}: {x.get('type', '')} {x.get('numero') or ''}, {str(x.get('ce_que_dit', ''))} ({srcs(x)})\n")
    print(f"{a.entity}: {len(main_)} acts, {len(ment)} mentions -> {od}/{a.entity}.md")


if __name__ == "__main__":
    main()
