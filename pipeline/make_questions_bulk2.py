"""Plan step A5 questions (free, no AI): ~1,400 everyday questions for prepared answers, batch 2.
Taken from the knowledge cards of DECREES and ARRÊTÉS whose card kind is "normative" (rules for people and institutions;
individual measures, ratifications, budgets and organisation charts left out). Same shape as questions-bulk1.json.
Per act: one Arabic and one French question that stand on their own (no "ce décret" / "هذا المرسوم" pointing back to a text
the reader cannot see), with the article the card says answers it. Most-cited acts first (graph.sqlite cited_by).
Only acts IN FORCE today (status engine, express repeals) and dated 1990 or later; questions naming a past year
("vacances judiciaires de 1998") are left out. Order: most-cited first, then most recent.
Acts already in batch 1 are skipped. Output: answer-bank/questions-bulk2.json
Usage: python3 make_questions_bulk2.py [--acts 700]
"""
import argparse, glob, json, os, re, sqlite3, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import legal_graph

HERE = os.path.dirname(os.path.abspath(__file__)); B = os.path.join(HERE, "answer-bank")
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
DEICTIC = re.compile(r"\b(ce|cet|cette|le présent|la présente|ledit|ladite)\s+(décret|arrêté|texte|acte|article|loi|ordonnance)\b|"
                     r"(هذا|هذه|المذكور|المذكورة)\s*(المرسوم|المقرر|القرار|النص|القانون|الأمر)|(المرسوم|المقرر|القرار|النص)\s+(هذا|المذكور)", re.I)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--acts", type=int, default=700); a = ap.parse_args()
    G = sqlite3.connect(f"file:{os.path.join(D, 'graph.sqlite')}?mode=ro", uri=True)
    cited = {}
    for ids, cb in G.execute("select act_ids, cited_by from node"):
        for aid in json.loads(ids) if (ids or "").startswith("[") else (ids or "").split(","):
            if aid:
                cited[aid.strip()] = max(cited.get(aid.strip(), 0), cb or 0)
    L = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True); today = time.strftime("%Y-%m-%d")
    PASTYEAR = re.compile(r"(?<!\d)(19\d\d|20[01]\d|202[0-4])(?!\d)")
    done = {q["source_act"] for q in json.load(open(os.path.join(B, "questions-bulk1.json")))}
    pool = []
    for f in glob.glob(os.path.join(HERE, "cards", "sonnet-5.5-final", "*.json")):
        r = json.load(open(f)); c = r.get("card") or {}; aid = r["act_id"]
        if aid.split(":")[1] not in ("décret", "arrêté") or c.get("kind") != "normative" or aid in done or c.get("truncated"):
            continue
        m = re.search(r"-(\d{4})$", aid)
        if not m or not 1990 <= int(m.group(1)) <= int(time.strftime("%Y")):
            continue
        st = legal_graph.status_at(L, aid, today)
        if (st or {}).get("status") not in ("presumed_in_force", "amended", "partly_repealed_contrary_provisions"):
            continue
        qs = {}
        for x in c.get("questions") or []:
            q, lang = (x.get("q") or "").strip(), x.get("lang")
            if lang in ("ar", "fr") and lang not in qs and 15 <= len(q) <= 220 and not DEICTIC.search(q) and not PASTYEAR.search(q):
                qs[lang] = {"q": q, "lang": lang, "source_article": x.get("article")}
        if len(qs) == 2:
            pool.append((cited.get(aid, 0), int(m.group(1)), aid, c.get("subjects") or [], qs))
    pool.sort(key=lambda t: (-t[0], -t[1], t[2]))
    out, i = [], 200000
    for cb, yr, aid, subj, qs in pool[:a.acts]:
        for lang in ("ar", "fr"):
            out.append({"id": i, "category": "bulk-card-2", "q": qs[lang]["q"], "lang": lang, "source_act": aid,
                        "source_article": qs[lang]["source_article"], "subjects": subj, "cited_by": cb}); i += 1
    json.dump(out, open(os.path.join(B, "questions-bulk2.json"), "w"), ensure_ascii=False, indent=1)
    print(f"eligible acts {len(pool)}; taken {min(a.acts, len(pool))} acts -> {len(out)} questions; "
          f"cited_by of the last act taken: {pool[min(a.acts, len(pool)) - 1][0] if pool else '-'}")


if __name__ == "__main__":
    main()
