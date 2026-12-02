"""D13 (27 Nov 2026): unlink French/Arabic "twins" that are two different acts.
act_index.py pairs the two editions by (type, number, year) only. The same number and year can belong to two different acts (two decree
series, homonyms), so some pairs join unrelated texts: e.g. ar:décret:50-2016 (keeping Mauritanian nationality, 17 Mar 2016) was paired
with fr:décret:50-2016 (renewal of a mining research permit, 5 Apr 2016). On the act page the "other edition" button then opened an
unrelated decree.
Rule (measured 27 Nov on 50 random pairs it selects, titles read in both languages: 50/50 different acts): the two editions are in
DIFFERENT issue numbers AND both dates are known AND they differ by more than 3 days (the status engine's own identity rule: beyond 3 days
the same number is another act in 427 of 437 checked cases, 24 Nov). Pairs in the SAME issue with different dates stay linked: those are
one act printed with two dates (the 176 confirmed findings). Pairs with a missing date stay linked.
Rule 2: pairs that a CONFIRMED finding (verified.jsonl, same_number_different_acts) proves are two different acts in the same issue, when
the finding read these acts' own pages (41). Rule 3: 2 pairs whose titles were read (REVIEWED). A re-link pass restores pairs that an earlier
version of rule 2 unlinked on file names alone (6 true pairs; found by the independent review of 27 Nov).
Each unlinked pair is written to the table twin_unlinked. Idempotent. Runs after fix_act_dates.py (dates corrected first) in
rebuild_all.sh / rebuild_from_acts.sh. The status engine does not use twin links (no status changes). Usage: python3 -I
unlink_false_twins.py [legal_graph.sqlite]
"""
import json, os, sqlite3, sys, time

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")


REVIEWED = [
    ("fr:décret:55-2006", "ar:décret:55-2006", "FR appoints the president and members of a council, AR appoints an adviser to the Military Council's cabinet"),
    ("fr:décret:52-2000", "ar:décret:52-2000", "FR grants Brick Capital a permit, AR grants Mauritanian nationality by naturalisation"),
]
_FP = os.path.join(os.path.dirname(D), "04-analyse", "findings", "verified.jsonl")
FIND = {json.loads(l)["key"]: json.loads(l) for l in open(_FP)} if os.path.exists(_FP) else {}


def main():
    db = sys.argv[1] if len(sys.argv) > 1 else os.path.join(D, "legal_graph.sqlite")
    c = sqlite3.connect(db)
    c.execute("create table if not exists twin_unlinked(act_id_ar, act_id_fr, date_ar, date_fr, issue_ar, issue_fr, rule, applied)")
    n_back = 0
    for ar, fr, rule in c.execute("select act_id_ar, act_id_fr, rule from twin_unlinked where rule like 'confirmed on the page images%'").fetchall():
        key = rule.rsplit("(", 1)[-1].rstrip(")")
        v = FIND.get(key)
        fw = c.execute("select file, page, twin_act_id from work where act_id = ?", (fr,)).fetchone()
        aw = c.execute("select file, page, twin_act_id from work where act_id = ?", (ar,)).fetchone()
        if not (fw and aw):
            continue
        if v and v.get("status") == "CONFIRMED" and v.get("kind") == "same_number_different_acts" and \
                (fw[0], fw[1]) == (v["fr"].get("file"), v["fr"].get("page")) and (aw[0], aw[1]) == (v["ar"].get("file"), v["ar"].get("page")):
            continue
        if fw[2] is None and aw[2] is None:
            c.execute("update work set twin_act_id = ? where act_id = ?", (ar, fr)); c.execute("update work set twin_act_id = ? where act_id = ?", (fr, ar))
        c.execute("delete from twin_unlinked where act_id_ar = ? and act_id_fr = ? and rule = ?", (ar, fr, rule)); n_back += 1
    pairs = c.execute("""select a.act_id, f.act_id, a.date, f.date, ia.issue, if_.issue
        from work a join work f on f.act_id = a.twin_act_id and f.twin_act_id = a.act_id
        join issue ia on ia.file = a.file join issue if_ on if_.file = f.file
        where a.edition = 'ar' and f.edition = 'fr' and ia.issue <> if_.issue and a.date is not null and f.date is not null
          and abs(julianday(a.date) - julianday(f.date)) > 3""").fetchall()
    today = time.strftime("%Y-%m-%d")
    for ar, fr, da, df, ia, if_ in pairs:
        c.execute("update work set twin_act_id = null where act_id in (?, ?)", (ar, fr))
        c.execute("insert into twin_unlinked values (?,?,?,?,?,?,?,?)",
                  (ar, fr, da, df, ia, if_, "different issue numbers and dates more than 3 days apart", today))
    n2 = 0
    for v in FIND.values():
        if v.get("status") != "CONFIRMED" or v.get("kind") != "same_number_different_acts":
            continue
        tc, ny = v["subject"].split(" ", 1); num, yr = ny.split("-")
        fr, ar = f"fr:{tc}:{int(num)}-{yr}", f"ar:{tc}:{int(num)}-{yr}"
        r = c.execute("select f.file, a.file, f.date, a.date, i1.issue, i2.issue, f.page, a.page from work f join work a on a.act_id = f.twin_act_id "
                      "join issue i1 on i1.file = f.file join issue i2 on i2.file = a.file where f.act_id = ? and a.act_id = ?", (fr, ar)).fetchone()
        if r and r[0] == v["fr"].get("file") and r[1] == v["ar"].get("file") and r[6] == v["fr"].get("page") and r[7] == v["ar"].get("page"):
            c.execute("update work set twin_act_id = null where act_id in (?, ?)", (ar, fr))
            c.execute("insert into twin_unlinked values (?,?,?,?,?,?,?,?)",
                      (ar, fr, r[3], r[2], r[5], r[4], f"confirmed on the page images: one number, two different acts ({v['key']})", today))
            n2 += 1
    for fr, ar, why in REVIEWED:
        r = c.execute("select f.date, a.date, i1.issue, i2.issue from work f join work a on a.act_id = f.twin_act_id join issue i1 on i1.file = f.file "
                      "join issue i2 on i2.file = a.file where f.act_id = ? and a.act_id = ?", (fr, ar)).fetchone()
        if r:
            c.execute("update work set twin_act_id = null where act_id in (?, ?)", (ar, fr))
            c.execute("insert into twin_unlinked values (?,?,?,?,?,?,?,?)", (ar, fr, r[1], r[0], r[3], r[2], f"titles read in both languages: {why}", today))
            n2 += 1
    c.commit()
    left = c.execute("select count(*) from work where edition = 'fr' and twin_act_id is not null").fetchone()[0]
    total = c.execute("select count(*) from twin_unlinked").fetchone()[0]
    print(f"pairs unlinked now: {len(pairs)} by the date rule, {n2} by findings/reviewed titles; re-linked: {n_back}; twin_unlinked holds {total}; French acts still paired: {left}")


if __name__ == "__main__":
    main()
