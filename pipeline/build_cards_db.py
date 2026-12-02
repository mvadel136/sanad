"""cards.sqlite: the knowledge cards (one per act, written by Sonnet 5.5 from the act text, 25 Nov) for the app and the search.
- card(act_id, kind, subjects, summary_ar, summary_fr, applies_to, truncated, json): shown next to an act (no AI at run time);
- cardq FTS (doc2query-style expansion): the card's questions, keywords and summaries, normalised like the Gazette index,
  so an everyday question can match the act whose card asks the same thing.
- A2 corrections applied when present (25 Nov): kind settled by title rules where Sonnet and Haiku disagreed
  (cards/verified-changes/_kind_by_rule.json) and "changes_other_acts" replaced by the targeted Sonnet check
  (cards/verified-changes/<act>.json). The original card files are never changed; the db column `verified` says what was replaced.
- source_card + srcq FTS: cards of the other public sources (A3, cards/sources-sonnet-5.5/): Constitutional Council,
  Supreme Court, Council of Ministers communiqués, constitutions.
Usage: uv run -q --with snowballstemmer python build_cards_db.py [--dir cards/sonnet-5.5-final]
"""
import argparse, glob, json, os, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from textnorm import tokens

OUT = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte/cards.sqlite")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--dir", default=os.path.join(HERE, "cards", "sonnet-5.5-final")); a = ap.parse_args()
    tmp = OUT + ".tmp"
    if os.path.exists(tmp):
        os.remove(tmp)
    db = sqlite3.connect(tmp)
    db.executescript("""
create table card(act_id primary key, kind, subjects, summary_ar, summary_fr, applies_to, truncated int, model, json, verified);
create virtual table cardq using fts5(toks, act_id UNINDEXED, field UNINDEXED, text UNINDEXED);
create table source_card(doc_id primary key, source, type, lang, date, title, doc_kind, summary_ar, summary_fr, outcome, json);
create virtual table srcq using fts5(toks, doc_id UNINDEXED, field UNINDEXED, text UNINDEXED);
""")
    VD = os.path.join(HERE, "cards", "verified-changes")
    kind_rule = json.load(open(os.path.join(VD, "_kind_by_rule.json"))) if os.path.exists(os.path.join(VD, "_kind_by_rule.json")) else {}
    n = q = nk = nc = 0
    files = {os.path.basename(f): f for f in glob.glob(os.path.join(a.dir, "*.json"))}
    redo = os.path.join(HERE, "cards", "sonnet-5.5-d5"); nd5 = 0
    for f in glob.glob(os.path.join(redo, "*.json")):
        try:
            if json.load(open(f)).get("card"):
                files[os.path.basename(f)] = f; nd5 += 1
        except json.JSONDecodeError:
            pass
    print(f"cards re-written after the act-text fix (D5): {nd5}")
    for f in files.values():
        r = json.load(open(f)); c = r.get("card")
        if not c:
            continue
        aid = r["act_id"]; n += 1; ver = []
        if aid in kind_rule and kind_rule[aid] and kind_rule[aid] != c.get("kind"):
            c["kind"] = kind_rule[aid]; ver.append("kind: title rule"); nk += 1
        vf = os.path.join(VD, aid.replace(":", "_") + ".json")
        if os.path.exists(vf) and os.path.dirname(f) != redo:
            v = json.load(open(vf))
            if v.get("changes") is not None and v.get("method", "").startswith("Sonnet"):
                c["changes_other_acts"] = v["changes"]; ver.append("changes_other_acts: " + v["method"]); nc += 1
            elif v.get("method", "").startswith("no passage"):
                ver.append("changes_other_acts: not checked (no numbered act near a change verb)")
        db.execute("insert or replace into card values (?,?,?,?,?,?,?,?,?,?)",
                   (aid, c.get("kind"), json.dumps(c.get("subjects") or [], ensure_ascii=False), c.get("summary_ar"), c.get("summary_fr"),
                    c.get("applies_to"), int(bool(c.get("truncated"))), r.get("model"), json.dumps(c, ensure_ascii=False), "; ".join(ver) or None))
        items = [("q", x.get("q")) for x in (c.get("questions") or [])]
        items += [("kw", " ".join(c.get("keywords_ar") or []) + " " + " ".join(c.get("keywords_fr") or []))]
        items += [("sum", c.get("summary_ar")), ("sum", c.get("summary_fr"))]
        for field, text in items:
            if text and text.strip():
                db.execute("insert into cardq values (?,?,?,?)", (" ".join(tokens(text)), aid, field, text)); q += 1
    ns = 0
    for f in glob.glob(os.path.join(HERE, "cards", "sources-sonnet-5.5", "*.json")):
        r = json.load(open(f)); c = r.get("card")
        if not c:
            continue
        ns += 1
        db.execute("insert or replace into source_card values (?,?,?,?,?,?,?,?,?,?,?)",
                   (r["doc_id"], r.get("source"), r.get("type"), r.get("lang"), r.get("date"), r.get("title"), c.get("doc_kind"),
                    c.get("summary_ar"), c.get("summary_fr"), c.get("outcome"), json.dumps(c, ensure_ascii=False)))
        items = [("q", x.get("q")) for x in (c.get("questions") or [])] + [("title", r.get("title"))]
        items += [("kw", " ".join(c.get("keywords_ar") or []) + " " + " ".join(c.get("keywords_fr") or []))]
        items += [("sum", c.get("summary_ar")), ("sum", c.get("summary_fr"))]
        for field, text in items:
            if text and text.strip():
                db.execute("insert into srcq values (?,?,?,?)", (" ".join(tokens(text)), r["doc_id"], field, text))
    db.commit(); db.close(); os.replace(tmp, OUT)
    print(f"cards {n} (kind corrected {nk}, changes replaced by the A2 check {nc}), indexed items {q}; source cards {ns} -> {OUT}")


if __name__ == "__main__":
    main()
