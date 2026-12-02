"""Plan task 5: point-in-time test set, from VERIFIED repeal events only (article-level extraction with the quote found verbatim in
the repealing act AND the target act present in the index). Templates (FR + AR), no LLM, so every expected answer is traceable:
  T1 "Le/La <type> n° <num> du <date> était-il encore en vigueur le <D_after>?"  -> expected: abrogé, by <repealing act>
  T2 "… était-il en vigueur le <D_before>?"                                      -> expected: en vigueur (presumed), not yet repealed
  T3 "Par quel texte <type> n° <num> du <date> a-t-il été abrogé ?"              -> expected: <repealing act number>
Output: temporal-eval.json [{id, q, lang, kind, expect_any: [...], expect_status, target, repealer, evidence}]
Usage: ~/venvs/general/bin/python -I temporal_testset.py [--n 60]
"""
import argparse, datetime, json, os, random, sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
FR_T = {"loi": "la loi", "ordonnance": "l'ordonnance", "décret": "le décret", "arrêté": "l'arrêté", "décision": "la décision"}
AR_T = {"loi": "القانون", "ordonnance": "الأمر القانوني", "décret": "المرسوم", "arrêté": "المقرر", "décision": "القرار"}
FR_M = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
AR_M = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


def fdate(d, lang):
    y, m, dd = map(int, d.split("-"))
    return f"{dd} {FR_M[m - 1]} {y}" if lang == "fr" else f"{dd} {AR_M[m - 1]} {y}"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=60); a = ap.parse_args()
    G = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True)
    rows = G.execute("""select e.act_id, e.date, e.target_class, e.target_number, e.target_year, e.source, w.date, w.title, r.title, e.target_date
                        from event e join work w on w.type_class=e.target_class and w.number=e.target_number and w.number_year=e.target_year
                        join work r on r.act_id=e.act_id
                        where e.kind='repeals' and e.method='sonnet-article' and e.confidence>=1.0 and e.target_article is null
                          and e.date is not null and w.date is not null and w.date < e.date""").fetchall()
    from datetime import date as _d
    rows = [r[:9] for r in rows if r[9] and abs((_d.fromisoformat(r[9]) - _d.fromisoformat(r[6])).days) <= 3]
    seen, items = set(), []
    random.seed(20261124); random.shuffle(rows)
    for rep, rdate, tc, tn, ty, src, tdate, ttitle, rtitle in rows:
        if (tc, tn, ty) in seen or tc not in FR_T:
            continue
        seen.add((tc, tn, ty))
        rnum = rep.split(":")[-1]
        r_n, r_y = rnum.rsplit("-", 1)
        if not (r_n.isdigit() and r_y.isdigit() and str(tn).isdigit()):
            continue
        expect_rep = [f"{r_n}-{r_y}", f"{r_y}-{r_n}", f"{int(r_n):03d}-{r_y}", f"{r_y}-{int(r_n):03d}"]
        d0, d1 = datetime.date.fromisoformat(tdate), datetime.date.fromisoformat(rdate)
        if (d1 - d0).days < 60:
            continue
        before = (d0 + (d1 - d0) / 2).isoformat(); after = min(d1 + datetime.timedelta(days=365), datetime.date(2026, 11, 1)).isoformat()
        lang = random.choice(["fr", "fr", "ar"])
        T = FR_T if lang == "fr" else AR_T
        name = f"{T[tc]} n° {int(tn):03d}-{ty} du {fdate(tdate, 'fr')}" if lang == "fr" else f"{T[tc]} رقم {int(tn):03d}-{ty} الصادر بتاريخ {fdate(tdate, 'ar')}"
        ev = {"target": f"{tc} {tn}-{ty} ({tdate})", "repealer": f"{rep} ({rdate})", "evidence": src}
        if lang == "fr":
            qs = [("T1", f"{name[0].upper() + name[1:]} était-il encore en vigueur le {fdate(after, 'fr')} ?", "repealed", expect_rep),
                  ("T2", f"{name[0].upper() + name[1:]} était-il en vigueur le {fdate(before, 'fr')} ?", "in_force", []),
                  ("T3", f"Par quel texte {name} a-t-il été abrogé ?", "repealed", expect_rep)]
        else:
            qs = [("T1", f"هل كان {name} لا يزال ساري المفعول بتاريخ {fdate(after, 'ar')}؟", "repealed", expect_rep),
                  ("T2", f"هل كان {name} ساري المفعول بتاريخ {fdate(before, 'ar')}؟", "in_force", []),
                  ("T3", f"ما هو النص الذي ألغى {name}؟", "repealed", expect_rep)]
        k, q, st, ex = random.choice(qs)
        items.append(dict(id=len(items) + 1, q=q, lang=lang, kind=k, expect_status=st, expect_any=ex, **ev))
        if len(items) >= a.n:
            break
    json.dump(items, open(os.path.join(HERE, "temporal-eval.json"), "w"), ensure_ascii=False, indent=1)
    import collections
    print(len(items), "items from", len(rows), "verified repeal events;", dict(collections.Counter((i["kind"], i["lang"]) for i in items)))


if __name__ == "__main__":
    main()
