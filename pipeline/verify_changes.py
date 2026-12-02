"""Plan step A2: resolve the knowledge cards where Sonnet and Haiku DISAGREE (measured 25 Nov on 5,347 pairs: 27% disagree;
kind 11.6%, changed acts 11.9%, effect 5.1%).
- kind: decided by fixed rules from the act title (no AI): finance law -> budget; nomination/naturalisation/promotion -> individual;
  ratification/approval of an agreement -> ratification; otherwise Sonnet's kind is kept.
- changes to other acts (what drives the in-force status): a TARGETED check. Sonnet reads only the passages of the act that
  mention another act near an amend/repeal verb (±250 characters, at most 6,000 characters) and returns the exact list.
Output: cards/verified-changes/<act>.json {"changes": [...], "kind_rule": ...}; the final card = Sonnet card with these fields
replaced (kept separately, never overwriting the original cards). Ledger variant 'cards-verify'.
Usage: ./sanad-run uv run -q --with boto3 python verify_changes.py --stop-usd 2300 [--workers 12] [--limit N]
"""
import argparse, concurrent.futures as cf, glob, json, os, re, sqlite3, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
import cards

D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
SD, HD, OUT = (os.path.join(HERE, "cards", x) for x in ("sonnet-5.5-final", "haiku-5.5-final", "verified-changes"))
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
VERB = re.compile(r"abrog|modifi|compl[eé]t|rempla|abroge|يلغ|ألغ|تلغ|يعدل|تعدل|عدل|يتمم|تتمم|يكمل|يحل محل|تحل محل", re.I)
ACTNUM = re.compile(r"(?:loi|ordonnance|d[ée]cret|arr[êe]t[ée]|d[ée]cision|code|قانون|أمر|مرسوم|مقرر|قرار|مدونة)[^\n]{0,40}?\d{1,4}\s*[-–/.]\s*\d{2,4}", re.I)
SYSTEM = """You check ONE thing in a Mauritanian legal text: which OTHER acts it amends, completes, repeals or replaces.
You get only the passages of the text that mention another act. Use ONLY these passages.
- "replaces": "abroge et remplace" / "يلغي ويحل محل"; "repeals": express repeal of a named act (whole act);
  "repeals_articles": repeal of named articles only (give them); "repeals_contrary": "abroge toutes dispositions contraires"
  (give the act only if one is named); "amends": changes named articles (give them); "completes": adds articles.
- An act merely cited ("Vu la loi…", "conformément à…") is NOT a change: leave it out.
- Copy act numbers and articles exactly as written.
Return ONLY JSON: {"changes": [{"act": "as written", "effect": "...", "articles": ["..."]}]}  ([] if none)."""


def norm_acts(c):
    return {re.sub(r"\D", "", (x.get("act") or "").translate(DIG))[-8:] for x in (c.get("changes_other_acts") or []) if re.search(r"\d", x.get("act") or "")}


def effects(c):
    return {(re.sub(r"\D", "", (x.get("act") or "").translate(DIG))[-8:], x.get("effect")) for x in (c.get("changes_other_acts") or [])}


def kind_rule(title):
    t = (title or "").lower()
    if re.search(r"loi\s+(?:de\s+)?finances|قانون\s+المالية", t):
        return "budget"
    if re.search(r"nomination|nommant|naturalis|promotion|تعيين|تجنيس|التجنس|ترقية", t):
        return "individual"
    if re.search(r"ratif|approbation\s+(?:de\s+l.)?(?:accord|convention)|autorisant\s+la\s+ratification|المصادقة|التصديق", t):
        return "ratification"
    return None


def passages(text):
    t = text or ""; spans = []
    for m in ACTNUM.finditer(t):
        a, b = max(0, m.start() - 250), min(len(t), m.end() + 250)
        if VERB.search(t[a:b]):
            spans.append((a, b))
    spans.sort(); merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return "\n…\n".join(t[a:b] for a, b in merged)[:6000]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stop-usd", type=float, required=True); ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--limit", type=int, default=0); a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    L = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True, check_same_thread=False)
    todo, kinds = [], {}
    for f in glob.glob(os.path.join(HD, "*.json")):
        s = os.path.join(SD, os.path.basename(f))
        if not os.path.exists(s):
            continue
        A = json.load(open(s)); Bc = json.load(open(f)).get("card"); Ac = A.get("card")
        if not Ac or not Bc:
            continue
        aid = A["act_id"]; title = (L.execute("select title from work where act_id=?", (aid,)).fetchone() or [""])[0]
        if Ac.get("kind") != Bc.get("kind"):
            kinds[aid] = kind_rule(title) or Ac.get("kind")
        if norm_acts(Ac) != norm_acts(Bc) or effects(Ac) != effects(Bc):
            todo.append(aid)
    json.dump(kinds, open(os.path.join(OUT, "_kind_by_rule.json"), "w"), ensure_ascii=False)
    if a.limit:
        todo = todo[:a.limit]
    print(f"kind disagreements resolved by rule: {len(kinds)}; change disagreements to check: {len(todo)}", flush=True)
    c = cards.client(); mid, pin, pout = cards.M["sonnet-5.5"]["id"], cards.M["sonnet-5.5"]["in"], cards.M["sonnet-5.5"]["out"]

    TL = threading.local()

    def job(aid):
        fp = os.path.join(OUT, aid.replace(":", "_") + ".json")
        if os.path.exists(fp):
            return "skip"
        if cards.ledger_total() >= a.stop_usd:
            return "STOP"
        if not hasattr(TL, "L"):
            TL.L = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True)
        text = (TL.L.execute("select text from act_text where act_id=?", (aid,)).fetchone() or [""])[0]
        ps = passages(text)
        if not ps.strip():
            json.dump({"act_id": aid, "changes": [], "method": "no passage mentions another act near a change verb"}, open(fp, "w"), ensure_ascii=False)
            return "empty"
        for attempt in range(3):
            try:
                t0 = time.time()
                r = c.converse(modelId=mid, system=[{"text": SYSTEM}, {"cachePoint": {"type": "default"}}],
                               messages=[{"role": "user", "content": [{"text": f"Act: {aid}\n\nPassages:\n{ps}"}]}], inferenceConfig={"maxTokens": 2500})
                break
            except Exception as e:
                if "ExpiredToken" in str(e):
                    return "EXPIRED"
                time.sleep(10 * (attempt + 1))
        else:
            return "ERR"
        u = r["usage"]
        cost = (u["inputTokens"] * pin + u.get("cacheReadInputTokens", 0) * pin * 0.1 + u.get("cacheWriteInputTokens", 0) * pin * 1.25 + u["outputTokens"] * pout) / 1e6
        raw = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
        with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "cards-verify", "model": "sonnet-5.5", "page": aid,
                                "in": u["inputTokens"], "out": u["outputTokens"], "cost_usd": round(cost, 6), "latency_s": round(time.time() - t0, 1),
                                "stop": r.get("stopReason")}) + "\n")
        m = re.search(r"\{.*\}", raw, re.S)
        try:
            ch = json.loads(m.group(0)).get("changes") if m else None
        except json.JSONDecodeError:
            ch = None
        json.dump({"act_id": aid, "changes": ch, "parse_error": ch is None, "raw": raw if ch is None else None, "cost_usd": round(cost, 6),
                   "method": "Sonnet 5.5 on change passages only"}, open(fp, "w"), ensure_ascii=False, indent=1)
        return "ok" if ch is not None else "parse"

    n = 0; cnt = {}
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for res in ex.map(job, todo):
            n += 1; cnt[res] = cnt.get(res, 0) + 1
            if res in ("STOP", "EXPIRED"):
                print(res); break
            if n % 500 == 0:
                print(n, cnt, f"ledger ${cards.ledger_total():.2f}", flush=True)
    print("done", n, cnt, f"ledger ${cards.ledger_total():.2f}")


if __name__ == "__main__":
    main()
