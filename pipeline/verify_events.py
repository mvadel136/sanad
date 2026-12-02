"""V1 (27 Nov 2026): check every change event of the status engine against the acting act's OWN words, with an AI reader and fixed checks.
Why: the status of a text (in force / amended / repealed) comes from 10,524 change events (repeals, repeals_contrary, amends, completes).
An independent judge found 25/40 events right before the rule checks of 25 Nov (event_check.py); the rules catch a wrong acting act,
not a wrong KIND (full vs partial repeal), a wrong TARGET (another act with the same number) or a wrong ARTICLE.
How (one call per acting act, all its events together):
  - the model gets the acting act (type, number, date, title), the passages of its text around each recorded quote (±700 characters),
    and for each event: the recorded kind, target and article, plus the target act(s) of that number in the corpus (date, title);
  - it answers per event: CORRECT | WRONG_KIND | WRONG_TARGET | WRONG_ARTICLE | NOT_A_CHANGE | UNSURE, the right value, and the EXACT
    sentence that proves it;
  - fixed check: the sentence must be found in the passages given (spaces, digits, hyphens normalised), else the verdict becomes UNSURE.
Nothing is changed in the data here: results go to v1-verify-<tag>.jsonl; adoption is a separate, measured step (status_check etc.).
Usage: ./sanad-run uv run -q --with boto3 python verify_events.py --model haiku --tag pilot --sample 60 --stop-usd 1990
       [--acts FILE (one acting act id per line)] [--workers 8]
"""
import argparse, collections, concurrent.futures as cf, functools, json, os, random, re, sqlite3, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
MODELS = {"haiku": ("eu.anthropic.claude-haiku-5-5", 0.11, 0.55), "sonnet": ("eu.anthropic.claude-sonnet-5-5", 2.2, 11.0)}
KINDS = ("repeals", "repeals_contrary", "amends", "completes")
DIGT = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
LOCK = threading.Lock()
SC = False

PROMPT = """Tu vérifies des « événements de modification » extraits automatiquement du Journal officiel de Mauritanie.
Un événement dit : l'ACTE AGISSANT modifie / complète / abroge un ACTE CIBLE (éventuellement un article précis).

<acte_agissant id="{aid}" type="{type}" numero="{number}" date="{date}">
Titre : {title}
Passages du texte (seule source autorisée) :
{passages}
</acte_agissant>

Événements enregistrés à vérifier :
{events}

Sens des types (tels que Sanad les utilise) :
- repeals SANS article = abrogation expresse de TOUT l'acte cible (« le décret X est abrogé », « abroge et remplace le décret X », « يلغى ») ;
- repeals AVEC un article enregistré = abrogation de CET article précis (Sanad le traite déjà comme partiel) : c'est CORRECT si la phrase abroge
  cet article, même si le reste de l'acte reste en vigueur ;
- repeals_contrary = abrogation des seules dispositions CONTRAIRES (« toutes dispositions antérieures contraires … notamment … »), ou d'une
  partie de l'acte définie par son objet (« en ce qui concerne … », « المتعلقة ب ») ;
- amends = modifie, remplace ou réécrit des articles (un ARTICLE « abrogé et remplacé » / « يلغى ويستبدل » = amends) ;
- completes = ajoute des articles ou alinéas.
Pour CHAQUE événement, réponds par un objet JSON dans une liste :
{{"e": <numéro de l'événement>, "verdict": "CORRECT|WRONG_KIND|WRONG_TARGET|WRONG_ARTICLE|NOT_A_CHANGE|UNSURE",
 "right_kind": "repeals|repeals_contrary|amends|completes|null", "right_target": "type numéro-année tel que l'acte le dit, ou null",
 "right_article": "article(s) visé(s) ou null", "proof": "la phrase EXACTE des passages qui le prouve, recopiée mot pour mot (max 300 caractères)",
 "why": "une phrase"}}
Règles :
- Juge uniquement d'après les passages. Si les passages ne permettent pas de décider, verdict UNSURE.
- WRONG_TARGET si la phrase vise un autre acte que l'acte du corpus auquel Sanad applique l'événement (autre numéro, autre année, ou un acte
  de même numéro dont la date ou l'objet écrit dans la phrase ne correspond pas). Les numéros s'écrivent de plusieurs façons : « 65.070 »,
  « 070-65 », « 70-1965 » et « 1965-070 » sont le même numéro ; ne compte pas cela comme une erreur.
- NOT_A_CHANGE si la phrase ne modifie rien (simple visa « Vu … », référence, citation, application).
- « Sont abrogées toutes dispositions contraires … notamment le décret X » : enregistré repeals_contrary = CORRECT ; enregistré repeals =
  WRONG_KIND sauf si la phrase dit que X est abrogé lui-même (« le décret X est abrogé »).
- Un article : WRONG_ARTICLE seulement si l'article enregistré n'est pas celui que la phrase vise.
- WRONG_KIND seulement si right_kind est DIFFÉRENT du type enregistré.
Réponds uniquement par la liste JSON."""


def norm(s):
    s = (s or "").translate(DIGT)
    s = re.sub(r"[-‐]\s*\n\s*", "", s)
    return re.sub(r"[\s   .,;:'’«»\"()\[\]-]+", "", s).lower()


def nmap(text):
    """Normalised text of an act and, for each normalised character, its position in the raw text (computed once per act)."""
    buf, idx = [], []
    for i, ch in enumerate(text or ""):
        for c in norm(ch):
            buf.append(c); idx.append(i)
    return "".join(buf), idx


def passage(text, quote, nm, width=700):
    """The window of the act's text around the quote, or None."""
    if not text or not quote:
        return None
    q = norm(quote)[:80]
    if len(q) < 12:
        return None
    j = nm[0].find(q)
    if j < 0:
        return None
    a = nm[1][j]
    return text[max(0, a - width): a + len(quote) + width]


def applied_targets(c, ev):
    """The act(s) the status engine APPLIES this event to (legal_graph.status_at): same class/number/year, and the event's target date
    within 3 days of the act's date, or no target date, or the subject check said SAME. Other homonyms are already ignored by the engine."""
    from datetime import date as _d
    rid, kind, tc, tn, ty, art, src, method, aid, td = ev
    out = []
    for t_id, t_date, t_title in targets(c, tc, tn, ty):
        far = False
        if td and t_date:
            try:
                far = abs((_d.fromisoformat(td) - _d.fromisoformat(t_date)).days) > 3
            except ValueError:
                far = False
        if far:
            sc = c.execute("select verdict from subject_check where act_id=? and target_class=? and target_number=? and target_year=? limit 1",
                           (aid, tc, tn, ty)).fetchone() if SC else None
            far = not (sc and sc[0] == "SAME")
        if not far:
            out.append((t_id, t_date, t_title))
    return out


@functools.lru_cache(maxsize=None)
def targets(c, cls, num, year):
    if not num or not year:
        return []
    n = str(num).lstrip("0") or "0"
    cands = {n, n.zfill(3), str(year)[2:] + n.zfill(3)}
    q = f"select act_id, date, substr(title,1,140) from work where type_class=? and number_year=? and number in ({','.join('?' * len(cands))}) limit 4"
    return c.execute(q, (cls, str(year), *cands)).fetchall()


def build(c, aid, evs):
    w = c.execute("select type_class, number, number_year, date, title from work where act_id=?", (aid,)).fetchone() or (None,) * 5
    t = c.execute("select text from act_text where act_id=?", (aid,)).fetchone()
    text = t[0] if t else ""
    nm = nmap(text)
    pas, lines = [], []
    for k, ev in enumerate(evs, 1):
        rid, kind, tc, tn, ty, art, src, method, _aid, td = ev
        try:
            quote = json.loads(src).get("quote") if src and src.startswith("{") else None
        except Exception:
            quote = None
        p = passage(text, quote, nm) if quote else None
        if p is None and quote:
            p = quote
        if p and not any(p in x or x in p for x in pas):
            pas.append(p)
        tg = applied_targets(c, ev)
        tgs = "; ".join(f"{a} du {d or '?'} « {ti} »" for a, d, ti in tg)
        lines.append(f"[{k}] enregistré : {kind} -> {tc} {tn}-{ty}" + (f", article {art}" if art else "") +
                     (f" (date de la cible écrite dans l'acte : {td})" if td else "") +
                     f" | méthode : {method} | acte du corpus auquel Sanad APPLIQUE cet événement : {tgs}" +
                     (f" | phrase enregistrée : « {re.sub(chr(10), ' ', quote)[:300]} »" if quote else ""))
    if not pas:
        pas = [(w[4] or "")[:600], text[:1500]]
    body = "\n---\n".join(x.strip() for x in pas)[:9000]
    return PROMPT.format(aid=aid, type=w[0], number=w[1], date=w[3] or "?", title=(w[4] or "")[:400], passages=body,
                         events="\n".join(lines)), body


def ledger_total():
    return sum(json.loads(l)["cost_usd"] for l in open(os.path.join(HERE, "ledger.jsonl")) if l.strip())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="haiku", choices=MODELS); ap.add_argument("--tag", default="pilot")
    ap.add_argument("--sample", type=int, default=0); ap.add_argument("--acts", default=None)
    ap.add_argument("--workers", type=int, default=8); ap.add_argument("--stop-usd", type=float, required=True)
    a = ap.parse_args()
    import boto3
    from botocore.config import Config
    model, pin, pout = MODELS[a.model]
    cl = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(read_timeout=300, retries={"max_attempts": 3}))
    c = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True, check_same_thread=False)
    global SC
    SC = bool(c.execute("select 1 from sqlite_master where name='subject_check'").fetchone())
    rows = c.execute(f"select rowid, act_id, kind, target_class, target_number, target_year, target_article, source, method, target_date from event "
                     f"where kind in ({','.join('?' * len(KINDS))}) order by act_id, rowid", KINDS).fetchall()
    by = collections.defaultdict(list); skipped = 0
    for r in rows:
        ev = (r[0], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[1], r[9])
        if applied_targets(c, ev):
            by[r[1]].append(ev)
        else:
            skipped += 1
    print(f"{skipped} events apply to no act of the corpus (homonym rule or target missing): not checked", flush=True)
    acts = sorted(by)
    if a.acts:
        want = {l.strip() for l in open(a.acts) if l.strip()}; acts = [x for x in acts if x in want]
    out = os.path.join(HERE, f"v1-verify-{a.tag}.jsonl")
    done = set()
    if os.path.exists(out):
        done = {json.loads(l)["act_id"] for l in open(out) if l.strip()}
    if a.sample:
        random.seed(27); acts = random.sample(acts, min(a.sample, len(acts)))
    todo = [x for x in acts if x not in done]
    print(f"{len(rows)} events in {len(by)} acting acts; to check now: {len(todo)} acts, {sum(len(by[x]) for x in todo)} events; model {model}", flush=True)
    spent = [0.0]; base = ledger_total()

    def one(aid):
        if base + spent[0] > a.stop_usd - 0.5:
            return None
        n_done = 0
        for k0 in range(0, len(by[aid]), 20):
            n_done += part(aid, by[aid][k0:k0 + 20]) or 0
        return n_done

    def part(aid, evs):
        with LOCK:
            prompt, body = build(c, aid, evs)
        for attempt in range(6):
            try:
                r = cl.converse(modelId=model, messages=[{"role": "user", "content": [{"text": prompt}]}], inferenceConfig={"maxTokens": 8000})
                break
            except Exception as e:
                print("retry", aid, type(e).__name__, flush=True); time.sleep(15 * (attempt + 1))
        else:
            return None
        u = r["usage"]; cost = (u["inputTokens"] * pin + u["outputTokens"] * pout) / 1e6
        raw = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
        i = raw.find("[")
        try:
            res, _ = json.JSONDecoder().raw_decode(raw[i:]) if i >= 0 else ([], 0)
        except Exception:
            res = []
        nb = norm(body)
        out_ev = []
        for k, ev in enumerate(evs, 1):
            m = next((x for x in res if isinstance(x, dict) and str(x.get("e")) == str(k)), None) or {}
            v = m.get("verdict") if m.get("verdict") in ("CORRECT", "WRONG_KIND", "WRONG_TARGET", "WRONG_ARTICLE", "NOT_A_CHANGE", "UNSURE") else "UNSURE"
            proof_ok = bool(m.get("proof")) and norm(m.get("proof"))[:60] in nb
            if v == "WRONG_KIND" and (m.get("right_kind") or "") == ev[1]:
                v = "CORRECT"
            if v != "CORRECT" and v != "UNSURE" and not proof_ok:
                v = "UNSURE"
            out_ev.append({"rowid": ev[0], "kind": ev[1], "target": f"{ev[2]} {ev[3]}-{ev[4]}", "article": ev[5], "method": ev[7],
                           "verdict": v, "model_verdict": m.get("verdict"), "proof_found": proof_ok, **{k2: m.get(k2) for k2 in ("right_kind", "right_target", "right_article", "proof", "why")}})
        with LOCK:
            spent[0] += cost
            with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
                f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": f"v1-verify-{a.tag}", "model": a.model + "-5.5",
                                    "page": aid, "in": u["inputTokens"], "out": u["outputTokens"], "cost_usd": round(cost, 6), "latency_s": 0,
                                    "stop": r.get("stopReason")}) + "\n")
            with open(out, "a") as f:
                f.write(json.dumps({"act_id": aid, "model": model, "stop": r.get("stopReason"), "events": out_ev}, ensure_ascii=False) + "\n")
        return len(out_ev)

    n = 0
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for k, res in enumerate(ex.map(one, todo), 1):
            n += res or 0
            if k % 50 == 0:
                print(f"{k}/{len(todo)} acts, {n} events, ${spent[0]:.2f}", flush=True)
    print(f"done: {n} events checked, ${spent[0]:.2f} -> {out}", flush=True)


if __name__ == "__main__":
    main()
