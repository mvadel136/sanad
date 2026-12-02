"""E1 (28 Nov 2026): English titles for the French acts, for an English-speaking jury, under the owner's rule (2-3 readings agree).
Reading 1: Claude Haiku 5.5 translates batches of 20 cleaned French titles (official legal English, nothing added or dropped).
Reading 2: Claude Sonnet 5.5 reviews each pair (French title, English title): OK, or WRONG with the reason.
Reading 3 (fixed rule): every number written in the French title (act numbers, dates, amounts) appears with the same digits in English.
Only titles passing all three are stored as "accepted"; the others keep the French title on the site. Nothing else is changed.
Output: <data>/titles_en.sqlite (act_id, title_fr, title_en, status, reason, model_tr, model_rev, ts).
Usage: ./sanad-run uv run -q --with boto3 python translate_titles.py --types loi,ordonnance --stop-usd 2150 [--limit N]
"""
import argparse, concurrent.futures as cf, json, os, re, sqlite3, sys, threading, time

import boto3
from botocore.config import Config

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
sys.path.insert(0, os.path.expanduser("~/Desktop/ai4good-uae-hackathon/submission/sanad-app/server"))
from titles import clean_title

TR = ("eu.anthropic.claude-haiku-5-5", 0.11, 0.55)
RV = ("eu.anthropic.claude-sonnet-5-5", 2.2, 11.0)
LOCK = threading.Lock()
IND = re.compile(r"nomin|nommant|naturalis|promotion|promu|retraite|titularis|r[ée]voc|admission|admis|d[ée]cor|gr[âa]ce|int[ée]gration|"
                 r"d[ée]tachement|mutation|reclass|avancement|disponibilit|licenci|radiation|\bM\.|\bMme|\bMM\.|\bMr\b|sieur|dame|membres? du|"
                 r"d[ée]sign|composition|m[ée]daille|distinction|ordre du m[ée]rite|concession|permis de|autorisation d.exercer|agr[ée]ment|cession|attribu", re.I)
P_TR = """Translate these titles of Mauritanian legal acts (Journal officiel, French edition) into English, as an official legal translator
would. Keep every number, date and act reference exactly (digits unchanged; dates as "23 March 2020"). Do not add or drop anything; keep
names of bodies (e.g. "Autorité de Régulation des Marchés Publics (ARMP)") with the French name in brackets after the English when it is a
proper name. Do not translate the act type and number at the start if present; the titles below start with what the act does.
JSON only: a list of {"i": <number>, "en": "..."} in the same order.
Titles:
{items}"""
P_RV = """You review English translations of titles of Mauritanian legal acts (French originals). For each pair, answer OK if the English
says exactly what the French says (meaning, legal terms, numbers, dates, names), with nothing added or dropped; WRONG otherwise, with a
short reason. Style differences are OK. JSON only: a list of {"i": <number>, "verdict": "OK|WRONG", "reason": "..."}.
Pairs:
{items}"""


def nums(s):
    """Numbers of a title as digit strings without leading zeros ("08 juillet" = "8 July"); a changed or dropped number still differs."""
    return sorted(re.sub(r"\D", "", m).lstrip("0") or "0" for m in re.findall(r"\d(?:[\d.,]|\s(?=\d{3}(?!\d)))*", s or "") if re.sub(r"\D", "", m))


def ledger(variant, model, u, cost):
    with LOCK, open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": variant, "model": model.split(".")[-1],
                            "page": "", "in": u["inputTokens"], "out": u["outputTokens"], "cost_usd": round(cost, 6), "latency_s": 0}) + "\n")


def call(cl, mdl, prompt, variant):
    model, pin, pout = mdl
    for attempt in range(6):
        try:
            r = cl.converse(modelId=model, messages=[{"role": "user", "content": [{"text": prompt}]}], inferenceConfig={"maxTokens": 12000}); break
        except Exception:
            time.sleep(15 * (attempt + 1))
    else:
        return None, 0.0
    u = r["usage"]; cost = (u["inputTokens"] * pin + u["outputTokens"] * pout) / 1e6
    ledger(variant, model, u, cost)
    raw = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
    i = raw.find("[")
    try:
        return json.JSONDecoder().raw_decode(raw[i:])[0], cost
    except Exception:
        return None, cost


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--types", default="loi,ordonnance"); ap.add_argument("--stop-usd", type=float, required=True)
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--workers", type=int, default=6); a = ap.parse_args()
    cl = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(read_timeout=300, retries={"max_attempts": 3}))
    src = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True)
    types = a.types.split(",")
    rows = src.execute(f"select act_id, title from work where act_id like 'fr:%' and type_class in ({','.join('?' * len(types))}) order by act_id", types).fetchall()
    out = sqlite3.connect(os.path.join(D, "titles_en.sqlite"), check_same_thread=False)
    out.execute("create table if not exists t(act_id primary key, title_fr, title_en, status, reason, model_tr, model_rev, ts)")
    done = {r[0] for r in out.execute("select act_id from t")}
    todo = [(aid, clean_title(t or "").strip()) for aid, t in rows if aid not in done]
    todo = [(aid, t) for aid, t in todo if len(t) >= 8]
    if "décret" in types:
        before = len(todo)
        todo = [(aid, t) for aid, t in todo if not (aid.startswith("fr:décret:") and IND.search(t))]
        print(f"individual decree titles excluded (personal data stays here): {before - len(todo)}", flush=True)
    if a.limit:
        todo = todo[:a.limit]
    base = sum(json.loads(l)["cost_usd"] for l in open(os.path.join(HERE, "ledger.jsonl")) if l.strip()); spent = [0.0]
    print(f"{len(todo)} titles to translate ({','.join(types)})", flush=True)
    batches = [todo[k:k + 20] for k in range(0, len(todo), 20)]

    def one(b):
        if base + spent[0] > a.stop_usd - 0.5:
            return 0
        tr, c1 = call(cl, TR, P_TR.replace("{items}", "\n".join(f"{n}. {t[:500]}" for n, (aid, t) in enumerate(b, 1))), "titles-en-tr")
        en = {str(x.get("i")): str(x.get("en") or "") for x in (tr or []) if isinstance(x, dict)}
        pairs = [(n, aid, t, en.get(str(n), "")) for n, (aid, t) in enumerate(b, 1)]
        rv, c2 = call(cl, RV, P_RV.replace("{items}", "\n".join(f"{n}. FR: {t[:500]}\n   EN: {e[:600]}" for n, aid, t, e in pairs if e)), "titles-en-rev")
        verdict = {str(x.get("i")): x for x in (rv or []) if isinstance(x, dict)}
        recs = []
        for n, aid, t, e in pairs:
            v = verdict.get(str(n), {})
            if not e:
                st, why = "no_translation", ""
            elif v.get("verdict") != "OK":
                st, why = "rejected_by_reviewer", str(v.get("reason") or "no review")[:300]
            elif nums(t) != nums(e):
                st, why = "rejected_by_number_rule", f"numbers FR {nums(t)} EN {nums(e)}"
            else:
                st, why = "accepted", ""
            recs.append((aid, t, e, st, why, TR[0], RV[0], time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())))
        with LOCK:
            spent[0] += c1 + c2
            out.executemany("insert or replace into t values (?,?,?,?,?,?,?,?)", recs); out.commit()
        return len(recs)

    n = 0
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for k, r in enumerate(ex.map(one, batches), 1):
            n += r
            if k % 20 == 0:
                print(f"{k}/{len(batches)} batches, {n} titles, ${spent[0]:.2f}", flush=True)
    st = dict(out.execute("select status, count(*) from t group by status").fetchall())
    print(f"done {n} titles, ${spent[0]:.2f}; all stored: {st}", flush=True)


if __name__ == "__main__":
    main()
