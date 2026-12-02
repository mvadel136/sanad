"""B3: knowledge base of the IGE assistant: passages + Cohere Embed v4 vectors (Bedrock, eu.cohere.embed-v4:0, $0.12 / 1M tokens).
Sources (each passage keeps its source for citation):
  - Gazette pages re-read by GPT-6.2 Sol (runs/{prio,whole,prod}/gpt-6.2-sol)
  - born-digital French IGE pages (PDF text layer, LexMR export index)
  - the 200 structured IGE act cards (06-base-assistant/ige-acts-structured.json)
  - ige.mr: page text (AR + FR) and its legal texts (archive 01-site-ige)
Output: ~/Desktop/ige-detachement/projet-E-agent-juridique/06-base-assistant/rag.sqlite (passages) + vectors.npy (float32, normalised)
Usage: ./sanad-run uv run --with boto3 --with numpy python build_rag.py --stop-usd 175
"""
import argparse, glob, json, os, re, sqlite3, time
import boto3, numpy as np
from botocore.config import Config

HERE = os.path.dirname(os.path.abspath(__file__))
E = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique")
OUT = os.path.join(E, "06-base-assistant")
PRICE = 0.12


def chunks(text, size=1400, overlap=200):
    text = re.sub(r"[ \t]+", " ", re.sub(r"<[^>]+>", " ", text)).strip()
    out, i = [], 0
    while i < len(text):
        j = min(len(text), i + size)
        if j < len(text):
            k = text.rfind("\n", i + size // 2, j)
            j = k if k > 0 else j
        out.append(text[i:j].strip()); i = j - overlap if j < len(text) else j
    return [c for c in out if len(c) > 40]


def sources():
    P = []
    for v in ("prio", "whole", "prod"):
        for f in glob.glob(os.path.join(HERE, "runs", v, "gpt-6.2-sol", "*.json")):
            r = json.load(open(f)); pg = r["page"]; fn = os.path.basename(pg["path"])
            t = "".join(b.get("text", "") for b in r["response"]["output"]["message"]["content"])
            P.append(("gazette_ocr", fn, pg["page"], pg["lang"], t))
    seen = {(p[1], p[2]) for p in P}
    W = json.load(open(os.path.join(E, "05-recherche-ocr", "IGE-PAGES-OCR-CONFIRMED.json")))
    want = {(w["file"], w["page"]) for w in W if w["kind"] == "fr_born_digital"}
    db = sqlite3.connect(f"file:{os.path.join(E, '05-recherche-ocr', 'data', 'index.sqlite')}?mode=ro", uri=True)
    for fn, p, raw in db.execute("select file, page, raw from page where engine='pdf_native'"):
        if (fn, p) in want and (fn, p) not in seen:
            P.append(("gazette_text_layer", fn, p, "fr", raw.replace(" ⏎ ", "\n")))
    notes = {}
    for line in open(os.path.join(E, "07-archive-ige", "data", "acts.jsonl"), encoding="utf-8"):
        x = json.loads(line); notes[(x["issue_file"], json.dumps(x.get("pages")), x.get("summary"))] = x.get("verification_notes") or []
    for a in json.load(open(os.path.join(OUT, "ige-acts-structured.json"))):
        vn = notes.get((a["issue_file"], json.dumps(a.get("pages")), a.get("summary")), [])
        if vn:
            a = dict(a); a["summary"] = (a.get("summary") or "") + " | VÉRIFICATION: " + " ".join(vn)
        card = (f"ACT: {a.get('act_type')} {a.get('act_number')} du {a.get('act_date')} — {a.get('title')}\n"
                f"Journal Officiel: {a['issue_file']} pages {a.get('pages')}\nRôle pour l'IGE: {a.get('ige_role')}\n"
                + (f"Intitulé de l'acte (retrouvé p.{a['act_heading_recovered']['page']}, à vérifier): {a['act_heading_recovered']['text']}\n" if a.get('act_heading_recovered') else "")
                + f"Résumé: {a.get('summary')}\nArticles sur l'IGE:\n" + "\n".join(f"- art. {x.get('article')}: {x.get('text')}" for x in (a.get('ige_articles') or [])))
        P.append(("act_card", a["issue_file"], (a.get("pages") or [None])[0], a.get("language") or "", card))
    for sec in open(os.path.join(E, "04-analyse", "DECOUVERTES-IGE.md"), encoding="utf-8").read().split("\n**"):
        if len(sec) > 80:
            P.append(("verified_findings", "DECOUVERTES-IGE.md", None, "fr", "CONSTATS VÉRIFIÉS (22 nov 2026) :: **" + sec))
    for x in json.load(open(os.path.join(OUT, "ige-acts-status.json"), encoding="utf-8"))["acts"]:
        P.append(("act_status", "ige-acts-status.json", None, "fr",
                  f"STATUT JURIDIQUE PAR DATE (vérifié) :: {x['act']} du {x['date']} [{x['theme']}] : {x['subject']}. "
                  f"Applicable du {x['valid_from'] or 'date inconnue'} au {x['valid_to'] or 'aujourd’hui (aucun texte postérieur trouvé)'}; "
                  f"statut : {x['status']}" + (f"; abrogé/remplacé par : {x['repealed_by']}" if x['repealed_by'] else "") + "."))
    for f in sorted(glob.glob(os.path.join(E, "07-archive-ige", "entity-files", "*.json"))):
        title = open(f[:-5] + ".md", encoding="utf-8").readline().replace("# Dossier d'entité : ", "").strip()
        for x in json.load(open(f, encoding="utf-8")):
            src = "; ".join(f"{s['doc']} p.{s['page']}" + (" (ancienne OCR)" if str(s.get("text_source", "")).startswith(("tesseract", "pdf_old")) else "")
                            for s in x.get("sources", [])[:4])
            P.append(("entity_file", os.path.basename(f), None, "fr",
                      f"DOSSIER D'ENTITÉ — {title} :: {x.get('type')} {x.get('numero') or ''} du {x.get('date') or 'date non lue'} "
                      f"[{x.get('role')}] : {x.get('titre') or ''}. {x.get('ce_que_dit') or ''} (Sources : {src})"))
    tl = open(os.path.join(OUT, "ige-timeline.md"), encoding="utf-8").read()
    head = "CHRONOLOGIE JURIDIQUE DE L'IGE (texte en vigueur / abrogé / modifié; un texte postérieur prévaut). "
    section = ""
    for line in tl.split("\n"):
        if line.startswith("## "):
            section = line[3:]
        elif line.startswith("| ") and not line.startswith("| Date") and not line.startswith("| Text on") and not line.startswith("|---"):
            P.append(("timeline", "ige-timeline.md", None, "fr", head + section + " :: " + line))
        elif line.startswith("**Who the IGE answers to"):
            P.append(("timeline", "ige-timeline.md", None, "fr", head + line))
    for lang in ("AR", "FR"):
        t = open(os.path.join(E, "01-site-ige", "texte-du-site", f"site-texte-{lang}.md"), encoding="utf-8").read()
        for sec in t.split("\n---\n"):
            m = re.search(r"URL: (\S+)", sec)
            P.append(("ige_mr_page", m.group(1) if m else "ige.mr", None, lang.lower(), sec))
    for f in glob.glob(os.path.join(E, "01-site-ige", "textes-juridiques", "*.txt")):
        if f.endswith(".ocr.txt") and os.path.exists(f.replace(".ocr.txt", ".txt")):
            continue
        P.append(("ige_mr_legal_text", os.path.basename(f), None, "ar" if "_Ar" in f else "fr", open(f, encoding="utf-8", errors="ignore").read()))
    return P


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stop-usd", type=float, required=True); a = ap.parse_args()
    assert os.environ.get("SANAD_AWS") == "1"
    led = os.path.join(HERE, "ledger.jsonl")
    spent = sum(json.loads(l)["cost_usd"] for l in open(led))
    rows = []
    for kind, src, page, lang, text in sources():
        m = re.search(r"jo-+(\d{4})-(\d+(?:-\d+)?(?:-bis)?)", src or "")
        prefix = (f"[Journal Officiel n° {m.group(2)} ({m.group(1)}), édition {'arabe' if lang == 'ar' else 'française'}, page PDF {page}] "
                  if m and kind in ("gazette_ocr", "gazette_text_layer") else "")
        for i, c in enumerate(chunks(text)):
            rows.append((kind, src, page, lang, i, prefix + c))
    est = sum(len(r[5]) for r in rows) / 2.5 / 1e6 * PRICE
    print(len(rows), "passages; estimated cost $%.2f" % est, flush=True)
    assert spent + est * 2 < a.stop_usd, "budget"
    client = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(retries={"max_attempts": 3}, read_timeout=120))
    vecs, tokens = [], 0
    for b in range(0, len(rows), 64):
        batch = [r[5][:6000] for r in rows[b:b + 64]]
        for attempt in range(30):
            try:
                resp = client.invoke_model(modelId="eu.cohere.embed-v4:0", contentType="application/json", accept="application/json",
                                           body=json.dumps({"texts": batch, "input_type": "search_document", "embedding_types": ["float"], "output_dimension": 1024}))
                break
            except Exception as e:
                time.sleep(60); last = e; print(f'network/API error {type(e).__name__}, retry {attempt + 1}/30', flush=True)
        else:
            raise last
        tokens += int(resp["ResponseMetadata"]["HTTPHeaders"].get("x-amzn-bedrock-input-token-count", 0))
        d = json.loads(resp["body"].read()); vecs.extend(d["embeddings"]["float"])
        if b % 1280 == 0:
            print(f"{b}/{len(rows)} tokens {tokens}", flush=True)
    V = np.array(vecs, dtype=np.float32); V /= np.linalg.norm(V, axis=1, keepdims=True)
    np.save(os.path.join(OUT, "vectors.npy"), V)
    db = os.path.join(OUT, "rag.sqlite")
    if os.path.exists(db):
        os.rename(db, db + ".prev")
    c = sqlite3.connect(db)
    c.execute("create table passage(id integer primary key, kind, source, page, lang, part, text)")
    c.executemany("insert into passage values (?,?,?,?,?,?,?)", [(i,) + r for i, r in enumerate(rows)])
    c.commit()
    cost = tokens / 1e6 * PRICE
    with open(led, "a") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "embed", "model": "cohere-embed-v4",
                            "page": f"{len(rows)} passages", "in": tokens, "out": 0, "cost_usd": round(cost, 6), "latency_s": 0, "stop": "ok"}) + "\n")
    print(f"done: {len(rows)} passages, {tokens} tokens, ${cost:.4f}")


if __name__ == "__main__":
    main()
