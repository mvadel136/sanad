"""How good is the NO-AI mode? Runs the 150 independent questions (questions-v3-independent.json) through the app's "texts only"
answer (prepared answers switched off) and checks whether a page the question-writer gave as evidence is on screen:
  - in an act card (the act's first page or one of the articles shown), or
  - in the list of closest Gazette pages;
and whether the ACT printed on an evidence page (or its twin in the other edition) is among the act cards.
"page" = same file and page; "near" = same file, page +-1 (an article that starts on the page before).
Free, offline, ~1 min. Usage (from sanad-app/):
  uv run -q --with fastapi --with uvicorn --with snowballstemmer --with numpy --with pillow --with boto3 python server/texts_eval.py [--out FILE]
"""
import argparse, collections, json, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import app as S

S.bank_match = lambda q, near=False: (None, 0, []) if near else (None, 0)

ap = argparse.ArgumentParser(); ap.add_argument("--out", default=None); a = ap.parse_args()
Q = json.load(open(os.path.join(S.BANK, "questions-v3-independent.json")))
rows, by = [], collections.defaultdict(collections.Counter)
for q in Q:
    if q["category"] == "unanswerable" or not q.get("evidence"):
        continue
    r = S.ask(q["q"])
    shown_cards, shown_pages = set(), set()
    for c in r["acts"]:
        f = c.get("file")
        if c.get("page"):
            shown_cards.add((f, c["page"]))
        for x in c.get("articles", []):
            if x.get("page"):
                shown_cards.add((f, x["page"]))
    for p in r["pages"]:
        shown_pages.add((p["file"], p["page"]))
    ev = {(e["file"], e["page"]) for e in q["evidence"]}
    ev_acts = set()
    for f, p in ev:
        for (aid, tw) in S.L.execute("select distinct a.act_id, w.twin_act_id from article a join work w using(act_id) where w.file=? and a.page=?", (f, p)):
            ev_acts.add(aid); ev_acts.add(tw)
    ev_acts.discard(None)
    ev_twin = set()
    for f, p in ev:
        for (n, tw) in S.L.execute("select a.art_no, w.twin_act_id from article a join work w using(act_id) where w.file=? and a.page=?", (f, p)):
            if tw and n is not None:
                ev_twin.add((tw, n))
    shown_arts = {(c.get("act_id"), x.get("no")) for c in r["acts"] for x in c.get("articles", [])}
    near = lambda S_: any((f, p + d) in S_ for f, p in ev for d in (-1, 0, 1))
    res = {"card_page": bool(ev & shown_cards), "card_near": near(shown_cards), "list_page": bool(ev & shown_pages),
           "any": bool(ev & (shown_cards | shown_pages)) or near(shown_cards | shown_pages), "act": bool(ev_acts & {c.get("act_id") for c in r["acts"]})}
    res["twin_art"] = bool(ev_twin & shown_arts)
    res["any_or_twin"] = res["any"] or res["twin_art"]
    k = (q["category"], q["lang"] + ("-hass" if q.get("dialect") else ""))
    by[k]["n"] += 1
    for kk, v in res.items():
        by[k][kk] += v
    rows.append({"id": q["id"], "lang": q["lang"], "cat": q["category"], **res, "q": q["q"][:90],
                 "acts": [c.get("act_id") for c in r["acts"]], "ev": sorted(ev)})
tot = collections.Counter()
for c in by.values():
    tot.update(c)
print("| category | lang | n | evidence page in an act card | +-1 page | in page list | page shown anywhere | right act shown (either edition) |\n|---|---|---|---|---|---|---|---|")
for (cat, lg), c in sorted(by.items()):
    print(f"| {cat} | {lg} | {c['n']} | {c['card_page']} | {c['card_near']} | {c['list_page']} | {c['any']} | {c['act']} |")
print(f"| **all** | | {tot['n']} | {tot['card_page']} | {tot['card_near']} | {tot['list_page']} | {tot['any']} ({100*tot['any']/tot['n']:.1f}%) | {tot['act']} ({100*tot['act']/tot['n']:.1f}%) |")
print(f"evidence page shown, or one of its articles shown in the other edition (same article number, twin act): {tot['any_or_twin']}/{tot['n']} "
      f"({100*tot['any_or_twin']/tot['n']:.1f}%); the strict count above is the headline")
if a.out:
    with open(a.out, "w") as f:
        for x in rows:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
