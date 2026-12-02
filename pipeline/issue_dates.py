"""Publication date of every JO issue (the date that normally starts a text's effect), read from the page headers
("JOURNAL OFFICIEL … 15 Août 1999 … 956" / "الجريدة الرسمية … بتاريخ 15 أغسطس 1999 … العدد 956"). Free, offline.
Method: on the first 6 pages of each file, every date found in the first 4 lines; the most frequent one wins (majority vote),
with its share of votes as confidence. Output: table issue(file, edition, issue, year, pub_date, votes, pages_seen, sha256, pages)
in 08-journal-officiel-texte/legal_graph.sqlite.
Usage: ~/venvs/general/bin/python -I issue_dates.py
"""
import collections, os, re, sqlite3, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from act_index import parse_date, heading_lines
D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
RX = re.compile(r"\d{1,2}\s*(?:er)?\s+[^\d\s/.\-:]{3,}\s+\d{4}|\d{1,2}\s*[/.\-]\s*\d{1,2}\s*[/.\-]\s*\d{4}")
g = sqlite3.connect(f"file:{os.path.join(D, 'gazette.sqlite')}?mode=ro", uri=True)
votes = collections.defaultdict(collections.Counter); meta = {}
for f, p, sha, issue, year, text in g.execute("select file, page, sha256, issue, year, text from page where page <= 6 and file like 'mauritanie-jo%'"):
    lang = "ar" if f.endswith("-ar.pdf") else "fr"
    meta.setdefault(f, (sha, issue, year))
    for line in heading_lines(text or "")[:4]:
        for m in RX.findall(line):
            d = parse_date(m, lang) or parse_date(m, "fr" if lang == "ar" else "ar")
            fy = re.search(r"jo-+(\d{4})", f)
            if d and fy and abs(int(d[:4]) - int(fy.group(1))) <= 1:
                votes[f][d] += 1
npages = dict(g.execute("select file, max(page) from page group by file"))
c = sqlite3.connect(os.path.join(D, "legal_graph.sqlite"))
c.execute("drop table if exists issue")
c.execute("create table issue(file primary key, edition, issue, year, pub_date, votes int, pages_seen int, sha256, pages int)")
rows = []
for f in meta:
    m = re.search(r"jo-+(\d{4})-(\d+(?:-\d+)?(?:-bis)?)", f)
    best = votes[f].most_common(1)
    rows.append((f, "ar" if f.endswith("-ar.pdf") else "fr", m.group(2) if m else meta[f][1], m.group(1) if m else meta[f][2],
                 best[0][0] if best else None, best[0][1] if best else 0, sum(votes[f].values()), meta[f][0], npages.get(f)))
c.executemany("insert into issue values (?,?,?,?,?,?,?,?,?)", rows); c.commit()
n = len(rows); k = sum(1 for r in rows if r[4])
print(f"{n} issue files; publication date found for {k} ({k / n:.0%}); FR/AR same date: ", end="")
d = {(r[2], r[3], r[1]): r[4] for r in rows}
pairs = [(v, d.get((i, y, "ar"))) for (i, y, e), v in d.items() if e == "fr" and d.get((i, y, "ar"))]
print(f"{sum(1 for a, b in pairs if a == b)}/{len(pairs)}")
