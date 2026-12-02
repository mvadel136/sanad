"""Regression check for the no-AI citizen search (article_search.article_hits): 12 everyday questions (FR, AR, Hassaniya) with the act
that must appear in the top 3 and, where known, the article. Free, offline, ~20 s. Run after any change to search or indexes.
Usage: uv run -q --with boto3 --with numpy --with snowballstemmer python citizen_check.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import article_search as A
from legal_agent import STOPW

CASES = [
    ("Quelle est la durée du congé de maternité ?", "fr:loi:17-2004", 39),
    ("ما هي مدة عطلة الأمومة؟", "ar:loi:17-2004", 39),
    ("Combien de jours de congé annuel pour un salarié ?", "fr:loi:17-2004", None),
    ("durée de la période d'essai", "fr:loi:17-2004", None),
    ("ولدي عندو 13 سنة، يكدر يخدم عند واحد فالحانوت؟", "ar:loi:17-2004", 153),
    ("مرتي طلكني، شنهو حقي في النفقة؟", "ar:loi:52-2001", None),
    ("ما هي عقوبة السرقة؟", "fr:ordonnance:162-1983", 351),
    ("Quel est le salaire minimum ?", "fr:décret:8-2006", None),
    ("Quel est l'âge de la majorité ?", "fr:ordonnance:126-1989", None),
    ("Quelle autorité protège les données personnelles ?", "fr:loi:20-2017", None),
    ("ما هي شروط تأسيس جمعية؟", "ar:loi:4-2021", None),
    ("Quelle est la peine pour esclavage ?", "fr:loi:31-2015|fr:loi:11-2013", None),
    ("Mon patron veut couper mon congé annuel en deux morceaux, il a le droit ?", "fr:loi:17-2004", 186),
    ("هل يجوز لصاحب العمل تقسيم عطلتي السنوية؟", "ar:loi:17-2004", 186),
    ("Combien de personnes faut-il pour créer une association ?", "fr:loi:4-2021", 2),
    ("بغينا نأسسو جمعية فالحي، كم شخص على الأقل يلزمنا؟", "ar:loi:4-2021|ar:décret:205-2021", None),
]


def main():
    act_ok = art_ok = art_n = 0
    for q, want, art in CASES:
        hits = A.article_hits(q, 3, frozenset(STOPW))
        ids = [a for a, _ in hits]
        ok = any(w in ids for w in want.split("|")); act_ok += ok
        shown = next((arts for a, arts in hits if a in want.split("|")), [])
        a_ok = None
        if art is not None:
            art_n += 1; a_ok = any(x["no"] == art for x in shown); art_ok += a_ok
        print(f"{'OK ' if ok else 'MISS'} {'' if a_ok is None else ('art OK ' if a_ok else 'art MISS')} {q[:55]} -> {ids}")
    print(f"act in top 3: {act_ok}/{len(CASES)}; exact article: {art_ok}/{art_n}")


if __name__ == "__main__":
    main()
