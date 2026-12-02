"""Date the change events whose acting act has no date of its own (26 Nov 2026). Free, fixed rule, idempotent.
Why: legal_graph.status_at applies an event only if its date is on or before the date asked. 1,239 of 6,139 change events (20%) had no
date (the acting act's heading gave none), so they were silently never applied. Example: loi 2015-031 art. 26 "abroge ...
notamment la loi n° 2007-048" was ignored, and Sanad called loi 2007-048 "presumed in force" (judged answer 410, 26 Nov).
Rule: an undated event gets the publication date of the Gazette issue that printed the acting act (issue.pub_date). A text takes effect
at the earliest on its publication, so this date is a safe bound: the change is never applied before it was printed.
The method gets the note " | date = issue publication" so the evidence shows where the date comes from.
An event whose clause event_check.py found on an issue's page ("acting act uncertain ... clause found in <file>") is dated by THAT issue;
an acting act id without a year ("...-None", reused across issues) is otherwise left undated (status_check 25 Nov question 22: dating it
by its work row's issue gave 1989 to a repeal printed in 2008).
Runs after event_check.py (rebuild_from_acts.sh); its note is placed before event_check's notes so a re-run of event_check keeps it.
Usage: python3 fill_event_dates.py [path/to/legal_graph.sqlite]
"""
import os, re, sqlite3, sys

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
NOTE = " | date = issue publication"
FOUND = re.compile(r"clause found in (\S+\.pdf)")
TAGS = (" | unverified:", " | acting act uncertain", " | reclassified:")


def main():
    db = sys.argv[1] if len(sys.argv) > 1 else os.path.join(D, "legal_graph.sqlite")
    c = sqlite3.connect(db)
    kinds = ("repeals", "repeals_contrary", "amends", "completes")
    allk = kinds + tuple(k + "_unverified" for k in kinds)
    q = ",".join("?" * len(allk))
    pub = {f: d for f, d in c.execute("select file, pub_date from issue where pub_date is not null and pub_date!=''")}
    wfile = {a: f for a, f in c.execute("select act_id, file from work")}
    rows = c.execute(f"select rowid, act_id, method from event where kind in ({q}) and (date is null or date='' or instr(method, ?) > 0)", allk + (NOTE,)).fetchall()
    upd, how = [], {"clause issue": 0, "acting act issue": 0, "left undated (act number without a year)": 0, "left undated (no issue date)": 0}
    for rid, aid, meth in rows:
        meth = meth or ""
        m = FOUND.search(meth)
        if m and m.group(1) in pub:
            d, src = pub[m.group(1)], "clause issue"
        elif aid.endswith("-None"):
            how["left undated (act number without a year)"] += 1; continue
        elif wfile.get(aid) in pub:
            d, src = pub[wfile[aid]], "acting act issue"
        else:
            how["left undated (no issue date)"] += 1; continue
        how[src] += 1
        if NOTE in meth:
            upd.append((d, meth, rid)); continue
        cut = min([meth.find(t) for t in TAGS if t in meth] or [len(meth)])
        upd.append((d, meth[:cut] + NOTE + meth[cut:], rid))
    c.executemany("update event set date=?, method=? where rowid=?", upd); c.commit()
    print(f"undated (or issue-dated) change events: {len(rows)}; {how} -> {db}")


if __name__ == "__main__":
    main()
