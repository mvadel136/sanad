"""Plan B6 step 1 (free): change events from the knowledge cards that the status engine does not have yet.
A change is a candidate only when TWO readings agree on (target type, number, year, effect): Sonnet card + Haiku card, or Sonnet card +
the targeted check (A2). Measured 25 Nov: where two readings agree, 0 wrong in the judged sample (n=9, small). Output:
cards/b6-candidates.jsonl (new events only) + a sample of 40 for an independent judge (cards/b6-judge-input.jsonl). Nothing is written to
legal_graph.sqlite here. Usage: python3 b6_candidates.py
"""
import glob, json, os, random, re, sqlite3, collections
HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
TYPES = [("loi", r"\bloi\b|قانون"), ("ordonnance", r"ordonnance|أمر"), ("décret", r"d[ée]cret|مرسوم"), ("arrêté", r"arr[êe]t[ée]|مقرر"),
         ("décision", r"d[ée]cision|قرار"), ("code", r"\bcode\b|مدونة")]
EFF = {"amends": "amends", "completes": "completes", "repeals": "repeals", "replaces": "repeals", "repeals_articles": "repeals_articles"}


def parse(s):
    t = (s or "").translate(DIG); low = t.lower()
    tc = next((k for k, p in TYPES if re.search(p, low)), None)
    m = re.search(r"(?<!\d)(\d{2,4})\s*[-–/.]\s*(\d{1,4})(?!\d)", t)
    if not tc or not m:
        return None
    a, b = m.group(1), m.group(2)
    if len(a) == 4 and 1950 <= int(a) <= 2026:
        return tc, int(b), int(a)
    if len(b) == 4 and 1950 <= int(b) <= 2026:
        return tc, int(a), int(b)
    if len(a) == 2:
        y = int(a); return tc, int(b), (1900 + y if y >= 50 else 2000 + y)
    return None


def keyset(lst):
    out = {}
    for x in lst or []:
        p = parse(x.get("act")); e = EFF.get(x.get("effect"))
        if p and e:
            out[(p[0], p[1], p[2], e)] = x
    return out


def main():
    L = sqlite3.connect(f"file:{D}/legal_graph.sqlite?mode=ro", uri=True)
    have = {(r[0], r[1], r[2], int(r[3]) if str(r[3]).isdigit() else r[3], int(r[4]) if str(r[4]).isdigit() else r[4])
            for r in L.execute("select act_id, kind, target_class, target_number, target_year from event where kind != 'publication'")}
    known = {(r[0], int(r[1]), int(r[2])) for r in L.execute("select type_class, number, number_year from work where number is not null and number_year is not null")
             if str(r[1]).isdigit() and str(r[2]).isdigit()}
    cnt = collections.Counter(); out = []
    for f in glob.glob(os.path.join(HERE, "cards", "sonnet-5.5-final", "*.json")):
        fn = os.path.basename(f); A = (json.load(open(f)).get("card") or {}).get("changes_other_acts")
        hf = os.path.join(HERE, "cards", "haiku-5.5-final", fn); vf = os.path.join(HERE, "cards", "verified-changes", fn)
        B = (json.load(open(hf)).get("card") or {}).get("changes_other_acts") if os.path.exists(hf) else None
        C = json.load(open(vf)).get("changes") if os.path.exists(vf) else None
        ka, kb, kc = keyset(A), keyset(B), keyset(C)
        aid = json.load(open(f))["act_id"]
        for k, x in ka.items():
            cnt["card changes parsed"] += 1
            agree = "sonnet+haiku" if k in kb else ("sonnet+targeted" if k in kc else None)
            if not agree:
                cnt["no second reading agrees"] += 1; continue
            tc, n, y, e = k
            if (aid, e, tc, n, y) in have or (aid, "repeals" if e == "repeals_articles" else e, tc, n, y) in have:
                cnt["already in the status engine"] += 1; continue
            if (tc, n, y) not in known:
                cnt["target act not in the index"] += 1; continue
            cnt["NEW candidate"] += 1
            out.append({"act_id": aid, "effect": e, "target": f"{tc} {n}-{y}", "target_key": [tc, n, y], "articles": x.get("articles"),
                        "as_written": x.get("act"), "agreement": agree})
    with open(os.path.join(HERE, "cards", "b6-candidates.jsonl"), "w") as fh:
        for x in out:
            fh.write(json.dumps(x, ensure_ascii=False) + "\n")
    random.seed(6); S = random.sample(out, min(40, len(out)))
    with open(os.path.join(HERE, "cards", "b6-judge-input.jsonl"), "w") as fh:
        for x in S:
            t = (L.execute("select text from act_text where act_id=?", (x["act_id"],)).fetchone() or [""])[0]
            fh.write(json.dumps({**x, "act_text_head": t[:6000], "act_text_chars": len(t)}, ensure_ascii=False) + "\n")
    print(dict(cnt), "| by effect:", collections.Counter(x["effect"] for x in out), "| by agreement:", collections.Counter(x["agreement"] for x in out))


if __name__ == "__main__":
    main()
