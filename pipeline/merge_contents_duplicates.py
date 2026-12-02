"""D15 (27 Nov 2026): acts read twice, once from the issue's table of contents (no year, no date) and once from their heading.
act_index.py keys an act by (edition, type, number, year). A contents line often prints the number without its year ("Décision n° 1585
portant admission à la retraite …………… 8"), so it became a separate act "…:1585-None" beside the real "…:1585-1986" of the same issue.
Measured 27 Nov: 2,516 acts have no number year; 1,554 of them have an act of the same type and number in the same issue with the same
title (20/20 sampled: the same act, contents page vs heading). 1,451 of these hold no article: they are empty shells (no search vector
points to them, no twin link, no finding names them). This step merges those 1,451 into the real act:
  - shells that are the acting act of article-level events are NOT merged (their id is shared across issues; R4 review);
  - their title-derived change events move to the real act, unless the real act already has the same event;
    their own publication event is dropped;
  - their rows in legal_graph.sqlite (work, act_text) and in acts.sqlite (act, act_fts) are removed, so title search returns the real act;
  - each merge is recorded in legal_graph.sqlite table act_merged (dup, real act, evidence).
The 103 duplicates that hold articles are left as they are (their articles would need checking first). Idempotent. Runs after
unlink_false_twins.py in rebuild_all.sh / rebuild_from_acts.sh. Usage: python3 -I merge_contents_duplicates.py [legal_graph.sqlite [acts.sqlite]]
"""
import collections, difflib, os, re, sqlite3, sys, time, unicodedata

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")


def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower().replace("’", "'"))
    return re.sub(r"[^a-z0-9؀-ۿ]+", " ", "".join(ch for ch in s if unicodedata.category(ch) != "Mn")).strip()


def same_title(a, b):
    a, b = norm(a), norm(b)
    if not a or not b:
        return False
    return difflib.SequenceMatcher(None, a[:60], b[:60]).ratio() >= 0.8 or b.startswith(a[:30]) or a.startswith(b[:30])


def main():
    db = sys.argv[1] if len(sys.argv) > 1 else os.path.join(D, "legal_graph.sqlite")
    adb = sys.argv[2] if len(sys.argv) > 2 else os.path.join(D, "acts.sqlite")
    c = sqlite3.connect(db)
    c.execute("create table if not exists act_merged(dup_id, act_id, evidence, applied)")
    rows = c.execute("select act_id, edition, type_class, number, number_year, file, page, title from work").fetchall()
    with_art = {a for (a,) in c.execute("select distinct act_id from article")}
    real = collections.defaultdict(list)
    for r in rows:
        if r[4] not in (None, "", "None"):
            real[(r[5], r[1], r[2], str(r[3]))].append(r)
    acting = {a for (a,) in c.execute("select distinct act_id from event where kind <> 'publication' "
                                      "and (method is null or method not like 'title wording%')")}
    merges = []
    for aid, ed, tc, num, ny, f, pg, title in rows:
        if ny not in (None, "", "None") or aid in with_art or aid in acting:
            continue
        cand = [r for r in real.get((f, ed, tc, str(num)), []) if same_title(title, r[7]) and (pg or 0) <= (r[6] or 0)]
        if len(cand) != 1:
            continue
        merges.append((aid, cand[0][0], f"same issue {f}, same type and number; contents line p.{pg} (no year) = heading p.{cand[0][6]}; "
                                        f"titles '{(title or '')[:50]}' / '{(cand[0][7] or '')[:50]}'"))
    a = sqlite3.connect(adb) if os.path.exists(adb) else None
    today = time.strftime("%Y-%m-%d")
    moved = dropped = 0
    for dup, act, ev in merges:
        for rowid, kind, tcl, tn, ty, tart in c.execute("select rowid, kind, target_class, target_number, target_year, target_article from event "
                                                        "where act_id = ?", (dup,)).fetchall():
            if kind == "publication" or c.execute("select 1 from event where act_id = ? and kind = ? and target_class is ? and target_number is ? "
                                                  "and target_year is ? and target_article is ?", (act, kind, tcl, tn, ty, tart)).fetchone():
                c.execute("delete from event where rowid = ?", (rowid,)); dropped += 1
            else:
                c.execute("update event set act_id = ? where rowid = ?", (act, rowid)); moved += 1
        c.execute("delete from act_text where act_id = ?", (dup,))
        c.execute("delete from work where act_id = ?", (dup,))
        c.execute("update work set twin_act_id = null where twin_act_id = ?", (dup,))
        c.execute("insert into act_merged values (?,?,?,?)", (dup, act, ev, today))
        if a:
            a.execute("delete from act where act_id = ?", (dup,))
            a.execute("delete from act_fts where act_id = ?", (dup,))
    c.commit()
    if a:
        a.commit()
    left = c.execute("select count(*) from work").fetchone()[0]
    print(f"duplicates merged now: {len(merges)} (events moved {moved}, dropped {dropped}); act_merged holds "
          f"{c.execute('select count(*) from act_merged').fetchone()[0]}; acts left {left}")


if __name__ == "__main__":
    main()
