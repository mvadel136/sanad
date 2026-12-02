"""Retrieval test set for the whole Journal officiel: one question per randomly chosen page, written by Claude Sonnet 5.5 from that
page only, so the right page is known (synthetic-query evaluation, as in BEIR / "InPars"; limits: questions written from the page share
its wording more than real users' questions do, hence the instruction to paraphrase, and the separate "no number" style).
Sample: stratified by edition (FR/AR) x era (1959-1979, 1980-1999, 2000-2014, 2015-2026), only pages with >= 600 characters of text.
Styles, in turn: precise (may cite a number or name), descriptive (no act number, no date: what a citizen or an inspector would ask),
and cross-language (question in the other language than the page).
Output: retrieval-eval.json [{id, q, lang_q, style, file, page, edition, era, text_source}]
Usage: ./sanad-run uv run -q --with boto3 python qgen.py --n 300 --stop-usd 1000
"""
import argparse, json, os, random, re, sqlite3, sys, time
import boto3
from botocore.config import Config

HERE = os.path.dirname(os.path.abspath(__file__))
G = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte/gazette.sqlite")
MODEL, PIN, POUT = "eu.anthropic.claude-sonnet-5-5", 2.2, 11.0
ERAS = [(1959, 1979), (1980, 1999), (2000, 2014), (2015, 2026)]
STYLE = {
    "precise": "a precise question whose answer is on this page (it may name the act, the body or the person concerned)",
    "descriptive": "a natural question that a citizen or a State inspector could ask, answered by this page, WITHOUT any act number, "
                   "date or page number, using your own words rather than the page's",
    "cross": "a natural question answered by this page, written in the OTHER language ({other}), without any act number",
}


def ledger_total():
    return sum(json.loads(l)["cost_usd"] for l in open(os.path.join(HERE, "ledger.jsonl")) if l.strip())


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=300); ap.add_argument("--stop-usd", type=float, required=True)
    a = ap.parse_args(); assert os.environ.get("SANAD_AWS") == "1"
    c = sqlite3.connect(f"file:{G}?mode=ro", uri=True)
    rows = c.execute("select file, page, text_source, text from page where length(text) >= 600 and file like 'mauritanie-jo%'").fetchall()
    strata = {}
    for fn, p, src, t in rows:
        m = re.search(r"jo-+(\d{4})", fn)
        if not m:
            continue
        y = int(m.group(1)); era = next((i for i, (lo, hi) in enumerate(ERAS) if lo <= y <= hi), None)
        ed = "ar" if fn.endswith("-ar.pdf") else "fr"
        if era is not None and not (ed == "ar" and y < 1989):
            strata.setdefault((ed, era), []).append((fn, p, src, t))
    random.seed(20261123)
    per = a.n // len(strata) + 1
    pick = [x + (k,) for k, v in sorted(strata.items()) for x in random.sample(v, min(per, len(v)))][:a.n]
    out_p = os.path.join(HERE, "retrieval-eval.json")
    out = json.load(open(out_p)) if os.path.exists(out_p) else []
    done = {(o["file"], o["page"]) for o in out}
    cl = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(retries={"max_attempts": 4}, read_timeout=120))
    for i, (fn, p, src, t, (ed, era)) in enumerate(pick):
        if (fn, p) in done:
            continue
        if ledger_total() > a.stop_usd - 1:
            sys.exit("stop-usd")
        style = ["precise", "descriptive", "cross"][i % 3]
        lang_q = ed if style != "cross" else ("fr" if ed == "ar" else "ar")
        other = "français" if ed == "ar" else "arabe"
        prompt = (f"Voici le texte d'une page du Journal officiel de Mauritanie.\n\n<page>\n{t[:6000]}\n</page>\n\n"
                  f"Écris {STYLE[style].format(other=other)}. Langue de la question : {'arabe' if lang_q == 'ar' else 'français'}. "
                  "La question doit pouvoir être répondue avec CETTE page, et viser son contenu principal (pas l'en-tête ni le numéro de page). "
                  "Si la page est illisible ou ne contient aucun contenu juridique ou administratif exploitable, réponds exactement SKIP. "
                  "Réponds par la question seule, sur une ligne.")
        for attempt in range(20):
            try:
                r = cl.converse(modelId=MODEL, messages=[{"role": "user", "content": [{"text": prompt}]}], inferenceConfig={"maxTokens": 200})
                break
            except Exception as e:
                print("retry", type(e).__name__, flush=True); time.sleep(30)
        else:
            continue
        u = r["usage"]; cost = (u["inputTokens"] * PIN + u["outputTokens"] * POUT) / 1e6
        with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "retrieval-eval", "model": "sonnet-5.5",
                                "page": f"{fn}:{p}", "in": u["inputTokens"], "out": u["outputTokens"], "cost_usd": round(cost, 6),
                                "latency_s": 0, "stop": r.get("stopReason")}) + "\n")
        q = "".join(b.get("text", "") for b in r["output"]["message"]["content"]).strip().split("\n")[0].strip()
        if q.upper().startswith("SKIP") or len(q) < 15:
            continue
        out.append({"id": len(out) + 1, "q": q, "lang_q": lang_q, "style": style, "file": fn, "page": p, "edition": ed,
                    "era": f"{ERAS[era][0]}-{ERAS[era][1]}", "text_source": src})
        json.dump(out, open(out_p, "w"), ensure_ascii=False, indent=1)
    print(len(out), "questions ->", out_p)


if __name__ == "__main__":
    main()
