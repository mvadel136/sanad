"""Search the WHOLE Journal officiel of Mauritania (1959-2026, French and Arabic). Works OFFLINE (no AWS, no LLM).
Every hit gives the issue, edition, PDF page, text source and whether its digits are reliable, plus the acts that start on that page
(type, number, date, probable issuing ministry) and the later acts whose title says they amend / repeal them.
Lists:
  1. same language  - normalised word search (Arabic light stemming, French Snowball), BM25
  2. other edition  - the question's words translated FR<->AR with the lexicon mined from 10,140 linked act titles
  3. meaning        - Cohere v4 vectors, only with --dense and an AWS session (adds a third list, fused by RRF)
Measured on 293 test questions (PHASE-REPORTS phase 9): list 1 puts the exact page in the top 20 for 55% of questions
(92% for precise questions); list 2 finds 23% of cross-language questions that list 1 misses.
Usage: uv run -q --with snowballstemmer --with numpy python search_gazette.py "question" [-k 8] [--year 2010-2026] [--dense]
"""
import argparse, os, re, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")


def page_info(g, a, f, p):
    src, rel, text = g.execute("select text_source, digits_reliable, text from page where file=? and page=?", (f, p)).fetchone() or ("", 0, "")
    acts = a.execute("select type_class, number, number_year, date, sector, substr(title,1,140) from act where file=? and page=?", (f, p)).fetchall()
    return src, rel, text, acts


def show(rank, f, p, g, a, G, q):
    src, rel, text, acts = page_info(g, a, f, p)
    m = re.search(r"jo-+(\d{4})-(\d+(?:-\d+)?(?:-bis)?)", f)
    where = f"JO n° {m.group(2)} ({m.group(1)}), édition {'arabe' if f.endswith('-ar.pdf') else 'française'}, page PDF {p}" if m else f"{f} p.{p}"
    print(f"\n#{rank}  {where}   [{src}; chiffres {'fiables' if rel else 'À VÉRIFIER sur l’image'}]")
    for tc, num, yr, date, sec, title in acts[:4]:
        print(f"    ACTE: {tc} {num}-{yr or '?'} du {date or '?'} — {sec} — {title}")
    for st in G.status(f, p)[:3]:
        print("    " + st)
    bp = G.best_passage(f, p, q)
    snippet = (bp[0] if bp else text)[:420].replace("\n", " ")
    print("    " + re.sub(r"^\[[^\]]+\]\s*", "", snippet))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("q", nargs="+"); ap.add_argument("-k", type=int, default=8)
    ap.add_argument("--year"); ap.add_argument("--dense", action="store_true")
    a = ap.parse_args(); q = " ".join(a.q)
    import legal_agent
    G = legal_agent.Gazette(dense=a.dense)
    g = sqlite3.connect(f"file:{os.path.join(D, 'gazette.sqlite')}?mode=ro", uri=True)
    ac = sqlite3.connect(f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro", uri=True)
    y0, y1 = (a.year.split("-") + [a.year])[:2] if a.year else ("0", "9999")
    keep = lambda L: [x for x in L if (m := re.search(r"jo-+(\d{4})", x[0])) and y0 <= m.group(1) <= y1]
    same, other = keep(G.words(q, n=200)), keep(G.words(q, translate=True, n=200))
    if a.dense:
        same = legal_agent.rrf([same, keep(G.dense(q, n=200))])
    print(f"=== Même langue{' + sens (Cohere)' if a.dense else ''} : {q}")
    for i, (f, p) in enumerate(same[:a.k]):
        show(i + 1, f, p, g, ac, G, q)
    rest = [x for x in other if x not in set(same[:a.k])][:max(3, a.k // 2)]
    if rest:
        print("\n=== Dans l'autre édition (mots traduits FR↔AR avec le lexique tiré des titres d'actes)")
        for i, (f, p) in enumerate(rest):
            show(i + 1, f, p, g, ac, G, q)


if __name__ == "__main__":
    main()
