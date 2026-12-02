"""Where is the key article of each context-recall miss (eval_context_recall.py) in the retrieval lists? (26 Nov 2026, offline)
For every missed question: the evidence article(s) (article table, the evidence page, quote found in the article text), then
  - its rank in the fine-tuned dense article list for the question and for the saved translation (top 300);
  - the rank of its act in article_hits(n_acts=30), and whether that article is one of the 2 shown for the act;
  - the rank of the evidence page in the word / dense / translated page lists (top 60).
Usage: SANAD_DENSE=1 uv run ... python miss_analysis.py 316,317,...
"""
import json, os, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
os.environ.setdefault("SANAD_KB_DENSE", "off")
import article_search, legal_agent
from eval_context_recall import found

AB = os.path.join(HERE, "answer-bank")
L = sqlite3.connect(f"file:{os.path.join(legal_agent.D, 'legal_graph.sqlite')}?mode=ro", uri=True)


def rank(lst, x):
    try:
        return lst.index(x) + 1
    except ValueError:
        return None


def main():
    ids = [int(x) for x in sys.argv[1].split(",")]
    Q = {q["id"]: q for q in json.load(open(os.path.join(AB, "questions-v3-independent.json")))}
    G = legal_agent.Gazette(dense=False)
    for i in ids:
        q = Q[i]; st = json.load(open(os.path.join(AB, "answers-final-x2", f"{i}.json"))); qq, xq = st["question"], st.get("cross_lang")
        dq = article_search.dense_rids(qq, 300); dx = article_search.dense_rids(xq, 300) if xq else []
        ah = article_search.article_hits(qq, 30, frozenset(legal_agent.STOPW)); ahx = article_search.article_hits(xq, 30, frozenset(legal_agent.STOPW)) if xq else []
        pw, pd, pt = G.words(qq), G.dense(qq), G.words(qq, translate=True)
        print(f"== {i} [{q['lang']}] {qq[:110]}")
        for e in q["evidence"]:
            f, p = e["file"], e["page"]
            arts = L.execute("select a.rowid, a.act_id, a.art_no, a.text from article a join work w using(act_id) where w.file=? and a.page in (?,?,?)",
                             (f, p, p - 1, p + 1)).fetchall()
            hit = [(r, a, n) for r, a, n, t in arts if found(e.get("quote"), t)]
            pr = (rank(pw, (f, p)), rank(pd, (f, p)), rank(pt, (f, p)))
            if not hit:
                print(f"   ev {f} p.{p}: no article holds the quote ({len(arts)} articles on p±1) | page rank words/dense/transl {pr} | quote: {e.get('quote', '')[:80]}")
                continue
            for r, a, n in hit[:2]:
                act_r = rank([x for x, _ in ah], a); act_rx = rank([x for x, _ in ahx], a)
                shown = any(r == L.execute("select rowid from article where act_id=? and art_no=? limit 1", (a, x["no"])).fetchone()[0]
                            for aa, xs in ah + ahx if aa == a for x in xs if x.get("no") is not None)
                print(f"   ev {a} art.{n} (rid {r}) dense q/x {rank(dq, r)}/{rank(dx, r)} | act in hits q/x {act_r}/{act_rx} shown {shown} | page rank w/d/t {pr}")


if __name__ == "__main__":
    main()
