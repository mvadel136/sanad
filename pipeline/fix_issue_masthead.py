"""Issue dates from the date PRINTED as the issue's date (26 Nov 2026, plan step D10). Free, no AI, idempotent.
Why: issue_dates.py takes the most frequent date in the first 4 lines of the first 6 pages. On summary pages the dates of the acts fill
those lines, so an act date can win: n° 1210 was dated 2010-01-20 (eight acts of 20 Jan in its summary) though its masthead prints
"28 Février 2010" and n° 1185 2009-01-20 though it prints "15 Février 2009". 143 French and 63 Arabic issues are dated out of
issue-number order.
Rule: only ANCHORED dates count, on every page of the issue:
  - French masthead: "<date> … <n>ème année" (the box "15 Février 2009 | 51ème année | N° 1185");
  - French running header: "Journal Officiel de la République Islamique de Mauritanie <date>";
  - Arabic running header / masthead: a date on the same line as "الجريدة الرسمية" (before or after it), or "بتاريخ <date>" on a line
    with "العدد".
  The winner needs a strict majority of the anchored readings and twice the runner-up, a year within 1 of the file's year, and must
  differ from the stored date. One reading alone may fill a MISSING date (if it fits between its neighbours in issue-number order) or
  replace a date that is out of order by one that is in order; otherwise >= 2 readings on distinct lines.
Every change is recorded in table issue_date_masthead(file, old_date, new_date, votes, anchored); runs after issue_dates.py and before
fix_issue_years.py (which then sees fewer year slips) and fill_event_dates.py.
Usage: python3 fix_issue_masthead.py [legal_graph.sqlite] [--dry] [--show N]
"""
import collections, os, re, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from act_index import parse_date, heading_lines

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
DATE = r"(\d{1,2}\s*(?:er)?\s*[^\d\s/.\-:|]{3,}\s*\d{4}|\d{1,2}\s*[/.\-]\s*\d{1,2}\s*[/.\-]\s*\d{4})"
FR_MAST = re.compile(DATE + r"[^\n]{0,12}?\d{1,3}\s*[èeé°]?\s*me\s+ann[ée]e", re.I)
FR_RUN = re.compile(r"Mauritanie\W{0,8}" + DATE + r"(?:[^\n\d]{0,90}?(\d{3,4})\b)?", re.I)
TASH = re.compile("[ً-ْـ]")
AR_RUN = (re.compile(DATE + r"[^\n\d]{0,12}الجريدة\s*الرسمية"), re.compile(r"الجريدة\s*الرسمية[^\n\d]{0,70}?" + DATE))
AR_MAST = re.compile(r"بتاريخ\s*:?\s*" + DATE)
AR_MAST2 = re.compile(DATE + r"\s*ال?سن[ةه]\s*\d")
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


FRM = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre", "decembre"]
DEACC = str.maketrans("éèêëûùôîïâàç", "eeeeuuoiiaac")


def pdate(s, lang):
    """act_index.parse_date after putting spaces between digits and letters ("15Novembre", "نوفمبر2017"); for French, an OCR-misspelled
    month is matched to the closest month name ("15 Scptembre 2003", "15 Octigbre 1999"; difflib ratio >= 0.75)."""
    import datetime, difflib
    s2 = re.sub(r"([^\d\s])(?=\d)", r"\1 ", re.sub(r"(\d)(?=[^\d\s])", r"\1 ", re.sub(r"(\d)\s*er\b", r"\1", s)))
    d = parse_date(s2, lang) or parse_date(s2, "fr" if lang == "ar" else "ar")
    if d:
        try:
            return datetime.date.fromisoformat(d).isoformat()
        except ValueError:
            return None
    if lang != "fr":
        return None
    m = re.match(r"\s*(\d{1,2})\s+(\S+)\s+(\d{4})", s2)
    if not m:
        return None
    c = difflib.get_close_matches(m.group(2).lower().translate(DEACC), FRM, n=1, cutoff=0.75)
    try:
        return datetime.date(int(m.group(3)), FRM.index(c[0]) + 1, int(m.group(1))).isoformat() if c else None
    except ValueError:
        return None


FR_TITLE = re.compile(r"JOURNAL\W{0,3}OFFICIEL\W{0,4}DE\W{0,2}LA\W{0,3}R[ÉE]PUBLIQUE", re.I)
FR_BEFORE = re.compile(DATE + r"\W{0,12}JOURNAL\W{0,3}OFFICIEL", re.I)
DATE_ONLY = re.compile(r"^\W{0,3}" + DATE + r"\W{0,2}$")


WEEKDAY = re.compile(r"\b(LUNDI|MARDI|MERCREDI|JEUDI|VENDREDI|SAMEDI|DIMANCHE)\s+(\d{1,2})\s*(?:er)?\s+([A-Za-zÀ-ÿ]{3,})", re.I)
WD = {"LUNDI": 0, "MARDI": 1, "MERCREDI": 2, "JEUDI": 3, "VENDREDI": 4, "SAMEDI": 5, "DIMANCHE": 6}


def weekday_date(m, fy):
    """Old mastheads print "MERCREDI 23 NOVEMBRE" with the year garbled by the OCR (n° 722-723). The weekday decides the year: kept only
    if exactly one year among the file's year +-1 puts that day and month on that weekday."""
    import datetime, difflib
    c = difflib.get_close_matches(m.group(3).lower().translate(DEACC), FRM, n=1, cutoff=0.75)
    if not c:
        return None
    ok = []
    for y in (fy - 1, fy, fy + 1):
        try:
            d = datetime.date(y, FRM.index(c[0]) + 1, int(m.group(2)))
        except ValueError:
            continue
        if d.weekday() == WD[m.group(1).upper()]:
            ok.append(d.isoformat())
    return ok[0] if len(ok) == 1 else None


def anchored(text, lang):
    """[(date string, issue number printed on the same header line or None)]"""
    out = []
    lines = (text or "").split("\n")
    for i, line in enumerate(lines):
        if lang == "fr":
            out += [(m.group(1), None) for m in FR_MAST.finditer(line)]
            out += [(m.group(1), m.group(2)) for m in FR_RUN.finditer(line)]
            if FR_TITLE.search(line) and not FR_RUN.search(line):
                out += [(m.group(1), None) for m in FR_BEFORE.finditer(line)]
                for j in (i - 1, i + 1):
                    if 0 <= j < len(lines):
                        m = DATE_ONLY.match(lines[j].strip())
                        if m:
                            out.append((m.group(1), None))
        else:
            l = TASH.sub("", line).translate(DIG)
            ms = [m for rx in AR_RUN for m in rx.finditer(l)] + ([m for m in AR_MAST.finditer(l)] if "العدد" in l else []) + list(AR_MAST2.finditer(l))
            if not ms:
                continue
            rest = l
            for m in ms:
                rest = rest.replace(m.group(1), " ")
            n = re.findall(r"(?<![\d/.\-])(\d{3,4})(?![\d/.\-])", rest)
            for d in dict.fromkeys(m.group(1) for m in ms):
                out.append((d, n[-1] if n else None))
    return out


def main():
    args = sys.argv[1:]
    show = int(args[args.index("--show") + 1]) if "--show" in args else 0
    if "--show" in args:
        del args[args.index("--show"):args.index("--show") + 2]
    dry = "--dry" in args
    db = next((a for a in args if not a.startswith("--")), os.path.join(D, "legal_graph.sqlite"))
    c = sqlite3.connect(db)
    g = sqlite3.connect(f"file:{os.path.join(D, 'gazette.sqlite')}?mode=ro", uri=True)
    c.execute("create table if not exists issue_date_masthead(file primary key, old_date, new_date, votes, anchored)")
    for f, old, new in c.execute("select file, old_date, new_date from issue_date_masthead").fetchall():
        c.execute("update issue set pub_date=? where file=? and pub_date is ?", (old, f, new))
    c.execute("delete from issue_date_masthead")
    stored = dict(c.execute("select file, pub_date from issue"))
    votes = collections.defaultdict(collections.Counter)
    own = collections.defaultdict(collections.Counter)
    other = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(set)))
    for f, p, text in g.execute("select file, page, text from page where file like 'mauritanie-jo%'"):
        if f not in stored:
            continue
        lang = "ar" if f.endswith("-ar.pdf") else "fr"
        fy = re.search(r"jo-+(\d{4})", f)
        fi = re.search(r"jo-+\d{4}-(\d+)", f)
        if lang == "fr" and p == 1 and fy:
            for m in WEEKDAY.finditer(text or ""):
                wd = weekday_date(m, int(fy.group(1)))
                if wd and not DATE_ONLY.match(m.group(0)):
                    votes[f][wd] += 1
        for s, num in anchored(text, lang):
            d = pdate(s, lang)
            if num and fi and int(num) != int(fi.group(1)) and abs(int(num) - int(fi.group(1))) <= 30:
                other[f][int(num)][d].add(p)
                continue
            if d and fy and abs(int(d[:4]) - int(fy.group(1))) <= 1:
                votes[f][d] += 1
                if num and fi and int(num) == int(fi.group(1)):
                    own[f][d] += 1
    def inum(f):
        m = re.search(r"jo-+\d{4}-(\d+)", f); return int(m.group(1)) if m else None
    ordered = {ed: sorted((inum(f), d) for f, d in stored.items() if d and inum(f) is not None and f.endswith("-ar.pdf") == (ed == "ar"))
               for ed in ("fr", "ar")}

    def fits(f, d):
        n, L = inum(f), ordered["ar" if f.endswith("-ar.pdf") else "fr"]
        prev = [x for m, x in L if m < n]; nxt = [x for m, x in L if m > n]
        return bool(prev and nxt) and prev[-1] <= d <= nxt[0]

    fixes, stats, shown = [], collections.Counter(), 0
    for f, cnt in votes.items():
        if sum(own[f].values()) >= 2:
            cnt = own[f]
        elif own[f]:
            cnt = cnt + own[f] + own[f]
        n = sum(cnt.values()); top2 = cnt.most_common(2); d, k = top2[0]; second = top2[1][1] if len(top2) > 1 else 0
        if k * 2 <= n or k < 2 * second or (k == 1 and stored[f] and not (fits(f, d) and not fits(f, stored[f]))):
            stats["no clear printed date"] += 1; continue
        if d == stored[f]:
            stats["printed date = stored date"] += 1; continue
        if k == 1 and not fits(f, d):
            stats["single reading out of order: left undated"] += 1; continue
        fixes.append((f, stored[f], d, k, n)); stats["fixed"] += 1
        if shown < show:
            shown += 1; print(f"  {f}: {stored[f]} -> {d}  ({k} of {n} anchored readings)")
    stats["no anchored date"] = len(stored) - len(votes)
    print(dict(stats))
    cand = []
    for f in sorted(other):
        own = dict(c.execute("select file, pub_date from issue")).get(f)
        for n, by_d in sorted(other[f].items()):
            for d, pg in sorted(by_d.items(), key=lambda x: str(x[0])):
                if len(pg) < 3:
                    continue
                kind = ("running header prints another issue number, same date" if d == own else
                        "running header prints another issue's number and date (stale header or foreign pages: check the issue's summary)")
                cand.append({"file": f, "issue_date": own, "printed_number": n, "printed_date": d, "pages": sorted(pg), "kind": kind})
                print(f"  {f} ({own}): {len(pg)} pages ({min(pg)}-{max(pg)}) print n° {n}, {d}: {kind}")
    out = os.path.join(os.path.dirname(D), "04-analyse", "findings", "issue-header-candidates.json")
    if not dry and os.path.isdir(os.path.dirname(out)):
        import json
        json.dump(cand, open(out, "w"), ensure_ascii=False, indent=1)
    if not dry:
        c.executemany("insert into issue_date_masthead values (?,?,?,?,?)", fixes)
        c.executemany("update issue set pub_date=? where file=?", [(x[2], x[0]) for x in fixes])
        c.commit()
    print(f"issue dates set from the printed masthead / running header: {len(fixes)}{' (dry run)' if dry else ''} -> {db}")


if __name__ == "__main__":
    main()
