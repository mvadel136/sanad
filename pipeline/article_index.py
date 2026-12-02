"""Article-level word index for the no-AI search mode (free, rebuilt from legal_graph.sqlite; rebuild_all.sh step 6b).
Why: in the texts-only mode the unit a citizen needs is the ARTICLE ("how long is maternity leave"), not the act title or the page.
Tokens are the same normalised forms as the page index (textnorm.tokens: Arabic light stemming, French Snowball), so the
FR<->AR lexicon can be applied to the question.
Each article also carries:
  trank       loi/ordonnance 0, décret 1, arrêté 2, décision 3, other 4 (general rules first)
  individual  1 if the act is an individual measure (appointment, naturalisation, leave of named persons, promotion, ...):
              these name private persons, so they are pushed down in a citizen search (they stay findable by number).
Output: 08-journal-officiel-texte/articles-fts.sqlite  · Usage: uv run -q --with snowballstemmer python article_index.py
"""
import os, re, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from textnorm import tokens
from live_view import live_articles

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
RANK = {"loi": 0, "ordonnance": 0, "constitution": 0, "décret": 1, "arrêté": 2, "décision": 3}
INDIVIDUAL = re.compile(
    r"(?<!dé)(?<!de)(?<!re)nomm|nomination|désignation de M|portant désignation|titularis|radiation|promotion|avancement d|admission à la retraite|mise à la retraite|"
    r"naturalis|nationalit|changement de nom|accordant (?:un |une |des )?(?:congé|bourse|pension|indemnité)|congé d|réintégration|intégration de|"
    r"reclassement|détachement|mise en disponibilité|licenciement|révocation|agrément de M|autorisant M|décernant|médaille|distinction|"
    r"régularisation de la situation|situation administrative|rappel de solde|"
    r"تعيين|يقضي بتعيين|ترقية|ترسيم|تجنيس|الجنسية|إحالة .* التقاعد|تقاعد|عزل|توشيح|وسام|اعتماد السيد|تسوية الوضعية|الوضعية الإدارية|يشطب|اكتتاب",
    re.I)

NEVER_INDIVIDUAL = {"loi", "ordonnance", "constitution"}
PROMO = re.compile(r"promotion|ترقية", re.I)
GENERAL = re.compile(r"programme|agence|office|fonds|centre|commission|conseil|direction|stratégie|politique|financement|création|"
                     r"organisation|fonctionnement|investissement|secteur|attributions|promotionnel|exportation|emploi|artisanat|"
                     r"مفوضية|برنامج|وكالة|صندوق|إنشاء|تنظيم|صلاحيات|الاستثمار|القطاع|سياسة|استراتيجية|تشغيل|الصناعة", re.I)


ID_NUMBER = re.compile(r"(\bNNI\b|N\.N\.I|numéro national d.identi|n° national d.identi|carte d.identité|\bCNI\b|رقم التعريف الوطني|"
                       r"الرقم الوطني للتعريف|بطاقة التعريف|الرقم الوطني)[\s\S]{0,60}?(?<![\d.,])\d{9,16}(?![\d.,]\d)", re.I)


def is_individual(tc, title):
    t = title or ""
    if tc in NEVER_INDIVIDUAL:
        return False
    hits = [m.group(0) for m in INDIVIDUAL.finditer(t)]
    if not hits:
        return False
    if all(PROMO.fullmatch(h) for h in hits) and GENERAL.search(t):
        return False
    return True


def main():
    G = live_articles(sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True))
    out = os.environ.get("SANAD_ARTFTS_OUT") or os.path.join(D, "articles-fts.sqlite")
    if os.path.exists(out):
        os.replace(out, out + ".prev")
    o = sqlite3.connect(out)
    o.execute("create virtual table art using fts5(toks, act_id unindexed, art_rowid unindexed, trank unindexed, individual unindexed, tokenize='unicode61')")
    title = {a: (tc, t or "") for a, tc, t in G.execute("select act_id, type_class, title from work")}
    batch, n, ni = [], 0, 0
    for rid, aid, text in G.execute("select rowid, act_id, text from article"):
        tc, t = title.get(aid, ("", ""))
        ind = int(is_individual(tc, t) or bool(ID_NUMBER.search(text or "")))
        ni += ind
        batch.append((" ".join(tokens(text[:4000])), aid, rid, RANK.get(tc, 4), ind))
        if len(batch) >= 5000:
            o.executemany("insert into art values (?,?,?,?,?)", batch); batch = []
        n += 1
    o.executemany("insert into art values (?,?,?,?,?)", batch); o.commit()
    o.execute("insert into art(art) values('optimize')"); o.commit()
    print(f"{n} articles indexed; {ni} in individual-measure acts (pushed down in citizen search)")


if __name__ == "__main__":
    main()
