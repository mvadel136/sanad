"""DF1 test: "the Constitution of Mauritania on a date" (eval_constitution.json, 12 questions). Free, offline, no AI.
Two checks per question:
  engine   from the data alone (legal_graph events + df1_constitution): is each expected article the wording in force on the date, and is the
           1991 wording out of force when it should be? (article-level version rule: an article of ordonnance 91-022 is in force until its
           first dated change; a revision law's article from its change date until the next change of that article; the consolidated
           text from its valid_from date)
  search   what the app shows: article_search.article_hits(q, 16) with the date as a hard filter (texts signed after it are dropped), the
           first 5 texts, exactly as /api/ask?on=<date>&texts=1 (the exercise adviser). "right" = the FIRST Constitution text shown is an
           expected one AND one of its shown articles is the expected article with the expected words and none of the wrong period's words.
           "wrong first" = the first Constitution text shown carries the wrong period's words (or an article listed under "wrong").
Run against any data folder (live or staged); dense meaning search as in the live app with --dense:
  SANAD_DATA=<dir> uv run -q --with boto3 --with numpy --with snowballstemmer [--with onnxruntime --with tokenizers] python eval_constitution.py [--dense]
"""
import argparse, json, os, re, sqlite3, sys

ap = argparse.ArgumentParser(); ap.add_argument("--dense", action="store_true"); ap.add_argument("--out")
ap.add_argument("--supersede", action="store_true", help="simulate the PROPOSED app rule (not in app.py): on a date, a Constitution article "
                "not in force is removed from its card; a card left with no article goes after the others")
a = ap.parse_args()
if a.dense:
    os.environ["SANAD_DENSE"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import article_search as A
from legal_agent import STOPW

L = A.L
FAMILY = {"ordonnance:22-1991", "constitution:1991-2017", "loi:14-2006", "loi:15-2012", "loi:21-2017", "loi:22-2017"}
fam = lambda aid: aid.split(":", 1)[1] in FAMILY
has_df1 = bool(L.execute("select 1 from sqlite_master where name='df1_constitution'").fetchone())


def changes(no):
    """dated changes of article `no` of ordonnance 91-022: [(date, acting act)]"""
    return sorted(L.execute("select date, act_id from event where target_class='ordonnance' and target_number='22' and target_year='1991' "
                            "and target_article=? and kind in ('amends','completes','repeals')", (str(no),)).fetchall())


def in_force(aid, target, d):
    ch = [x for x in changes(target) if x[0] and x[0] <= d]
    tw = {aid, (L.execute("select twin_act_id from work where act_id=?", (aid,)).fetchone() or [None])[0]}
    if aid.endswith(":ordonnance:22-1991"):
        return not ch
    if ":constitution:" in aid:
        vf = L.execute("select valid_from from df1_constitution where act_id=?", (aid,)).fetchone() if has_df1 else None
        return bool(vf) and d >= vf[0]
    return bool(ch) and ch[-1][1] in tw


def quoted(x):
    """a revision law's article that carries constitutional wording ("Article 26 (nouveau)", "«Article 31: les mots …"), not its own clause"""
    return bool(re.search(r"nouveau|جديدة", x["label"] or "", re.I) or re.match(r"\s*[«\"“]", x.get("text_raw") or x["label"] or ""))


def supersede(hits, d):
    keep, later = [], []
    for aid, arts in hits:
        if not fam(aid):
            keep.append((aid, arts)); continue
        ok = [x for x in arts if (":loi:" in aid and not quoted(x)) or in_force(aid, x["no"], d)]
        (keep if ok else later).append((aid, ok or arts))
    return keep + later


def text_ok(aid, txt, it):
    ed = aid[:2]
    t = re.sub(r"\s+", " ", txt or "")
    return all(s in t for s in it["must"].get(ed, [])) and not any(s in t for s in it["must_not"].get(ed, []))


def main():
    items = json.load(open(os.path.join(HERE, "eval_constitution.json")))["items"]
    date_of = lambda aid: (L.execute("select date from work where act_id=?", (aid,)).fetchone() or [None])[0]
    rows, n_eng, n_right, n_wrong, n_any = [], 0, 0, 0, 0
    for it in items:
        d = it["date"]
        exists = [e for e in it["expect"] if L.execute("select 1 from work where act_id=?", (e[0],)).fetchone()]
        eng = bool(exists) and all(in_force(e[0], e[2], d) for e in exists) and \
            all(not in_force(w[0], w[1], d) for w in it.get("wrong", []))
        hits = [(aid, arts) for aid, arts in A.article_hits(it["q"], 16, frozenset(STOPW)) if (date_of(aid) or "0000") <= d]
        if a.supersede and has_df1:
            hits = supersede(hits, d)
        hits = hits[:5]
        exp = {(e[0], e[1]) for e in it["expect"]}
        wrong = {(w[0], w[1]) for w in it.get("wrong", [])}
        first = next(((aid, arts) for aid, arts in hits if fam(aid)), None)
        right = bool(first) and any((first[0], x["no"]) in exp and text_ok(first[0], x["text"], it) for x in first[1])
        bad = bool(first) and (any((first[0], x["no"]) in wrong for x in first[1]) or
                               any(s in re.sub(r"\s+", " ", x["text"]) for x in first[1] for s in it["must_not"].get(first[0][:2], [])))
        anyw = any((aid, x["no"]) in exp and text_ok(aid, x["text"], it) for aid, arts in hits for x in arts)
        n_eng += eng; n_right += right; n_wrong += bad; n_any += anyw
        shown = [f"{aid}#{','.join(str(x['no']) for x in arts)}" for aid, arts in hits]
        rows.append({"id": it["id"], "date": d, "engine": eng, "right_first": right, "wrong_first": bad, "right_in_top5": anyw, "shown": shown})
        print(f"{it['id']} {d} {it['topic'][:38]:38} engine {'OK ' if eng else 'NO '} search {'RIGHT' if right else ('WRONG' if bad else 'miss ')}"
              f"{' (in top 5)' if anyw and not right else ''} | {' '.join(shown[:5])}")
    print(f"engine (data) correct: {n_eng}/{len(items)}; search first Constitution text right: {n_right}/{len(items)}; "
          f"wrong period's wording first: {n_wrong}/{len(items)}; right wording in the 5 texts shown: {n_any}/{len(items)}"
          f"  [data {A.D}{', dense' if A.DENSE else ', words only'}{', + proposed supersede rule' if a.supersede else ''}]")
    if a.out:
        json.dump(rows, open(a.out, "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
