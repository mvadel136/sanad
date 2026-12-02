"""Fix the YEAR of an issue date when the issue-number order proves it (26 Nov 2026). Free, fixed rule, idempotent.
Why: issue.pub_date is read from the page headers; a misread or misprinted year puts an issue a year away from its neighbours
(Arabic n° 1132 "2005-12-15" between 2006-11-30 and 2006-12-30; n° 29 "1959-03-16" between March and April 1960). These dates are shown
on the site and, since 26 Nov, date the change events whose acting act had no date (fill_event_dates.py).
Rule, per edition, issues in number order: an issue whose date is before its previous neighbour or after its next one (nearest dated
issues) gets the SAME month and day with the year of a neighbour, only if that date then fits between the two neighbours. Anything
else is left as it is (the messy 2010 French run cannot be fixed from the order alone); the two neighbours must be <= 120 days apart.
Every change is recorded in table issue_date_fix(file, old_date, new_date, prev_issue, prev_date, next_issue, next_date).
Runs after issue_dates.py and before fill_event_dates.py.
Usage: python3 fix_issue_years.py [legal_graph.sqlite] [--dry]
"""
import os, re, sqlite3, sys
from datetime import date

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")


def num(i):
    m = re.match(r"(\d+)", str(i or ""))
    return int(m.group(1)) if m else None


def main():
    db = next((a for a in sys.argv[1:] if not a.startswith("--")), os.path.join(D, "legal_graph.sqlite"))
    dry = "--dry" in sys.argv
    c = sqlite3.connect(db)
    c.execute("create table if not exists issue_date_fix(file primary key, old_date, new_date, prev_issue, prev_date, next_issue, next_date)")
    for f, old in c.execute("select file, old_date from issue_date_fix").fetchall():
        c.execute("update issue set pub_date=? where file=?", (old, f))
    c.execute("delete from issue_date_fix")
    fixes = []
    for ed in ("fr", "ar"):
        rows = sorted([(num(i), d, f) for f, i, d in c.execute("select file, issue, pub_date from issue where edition=? and pub_date like '____-__-__'", (ed,))
                       if num(i)], key=lambda x: (x[0], x[2]))
        for k in range(1, len(rows) - 1):
            n, d, f = rows[k]
            (pn, pd, _), (nn, nd, _) = rows[k - 1], rows[k + 1]
            if pd <= d <= nd or not (pd <= nd):
                continue
            if (date.fromisoformat(nd) - date.fromisoformat(pd)).days > 120:
                continue
            for y in sorted({pd[:4], nd[:4]}):
                try:
                    cand = date(int(y), int(d[5:7]), int(d[8:10])).isoformat()
                except ValueError:
                    continue
                if cand != d and pd <= cand <= nd:
                    fixes.append((f, d, cand, pn, pd, nn, nd)); rows[k] = (n, cand, f); break
    for x in fixes:
        print(f"  {x[0]}: {x[1]} -> {x[2]}  (n° {x[3]} {x[4]} | n° {x[5]} {x[6]})")
    if not dry:
        c.executemany("insert into issue_date_fix values (?,?,?,?,?,?,?)", fixes)
        c.executemany("update issue set pub_date=? where file=?", [(x[2], x[0]) for x in fixes])
        c.commit()
    print(f"issue years fixed: {len(fixes)}{' (dry run)' if dry else ''} -> {db}")


if __name__ == "__main__":
    main()
