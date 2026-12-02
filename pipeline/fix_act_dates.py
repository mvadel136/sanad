"""D12b/D12c (27 Nov 2026): act dates that WE misread, corrected with the proof. Part 1 (D12b): one by one from the page images (no general
rule, see below). Part 2 (D12c): Arabic acts dated with another date of their heading get their own signature date (rule below).
Found by late_act_dates.py (acts dated > 31 days after the issue that prints them, 48). The page images showed two causes:
  - Gazette misprints (e.g. décret 66.253 printed "26 décembre 1967" in n° 200-201 of 15 Feb 1967; arrêté 530 printed 1979 in a 1970
    issue; the Arabic décret 189-2001 printed "26 دجمبر 2002" in n° 1017 of 28 Feb 2002). These are KEPT AS PRINTED (the act page says the
    date is later than its issue; see web/app.js lateDate). A general "put the number's year back" rule would wrongly rewrite them.
  - Our misreadings: the 2003 French scans have a flat-topped 3 that the OCR read as 5 ("2005"), and the Arabic twins inherited it. Only
    these are corrected here, each checked on the French page IMAGE and, for the Arabic twins, on their own Arabic page text.
Each change is written to the table act_date_fix (old, new, evidence). Idempotent: a row changes only if it still holds the misread date.
Also corrects the act's "publication" event, which carries the same date. Runs in rebuild_all.sh / rebuild_from_acts.sh after
recover_twins_ar.py. Usage: python3 -I fix_act_dates.py [legal_graph.sqlite]
"""
import datetime, os, re, sqlite3, sys, time

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
IMG = "French page image read 27 Nov 2026"
FIXES = [
    ("fr:décret:31-2003", "2005-03-27", "2003-03-27", f"{IMG}: n° 1044 (15 Apr 2003) p.5 'Décret n°031 - 2003 du 27 mars 2003'"),
    ("fr:décret:32-2003", "2005-03-27", "2003-03-27", f"{IMG}: n° 1044 p.5 'Décret n°032 - 2003 du 27 mars 2003'"),
    ("fr:décret:69-2003", "2005-06-25", "2003-06-25", f"{IMG}: n° 1049 (30 Jun 2003) p.5 'Décret n°069 - 2003 du 25 juin 2003'"),
    ("fr:décret:56-2003", "2005-08-18", "2003-08-18", f"{IMG}: n° 1054 (15 Sep 2003) p.9 'Décret N° 2003 - 56 du 18 Août 2003'"),
    ("fr:décret:62-2003", "2005-09-17", "2003-09-17", f"{IMG}: n° 1055 (30 Sep 2003) p.7 'Décret n°2003 - 062 du 17 septembre 2003'"),
    ("ar:décret:32-2003", "2005-03-27", "2003-03-27", "Arabic page text n° 1044-ar p.5 'مرسوم رقم 032- 2003 صادر بتاريخ 2003/3/27' + French image"),
    ("ar:décret:69-2003", "2005-06-25", "2003-06-25", "Arabic page text n° 1049-ar p.3 'مرسوم رقم 069- 2003 صادر بتاريخ 2003/6/25' + French image"),
    ("ar:décret:62-2003", "2005-09-17", "2003-09-17", "Arabic page text n° 1055-ar p.7 'مرسوم رقم 2003- 062 صادر بتاريخ 2003/9/17' + French image"),
    ("fr:arrêté:320-1984", "1984-06-09", "1981-06-09", f"{IMG}: n° 544-545 (24 Jun 1981) p.28 'ARRETE n° 320 du 9 juin 1981'"),
    ("fr:décret:83-1985", "1985-09-06", "1983-09-05", f"{IMG}: n° 598-599 (28 Sep 1983) p.5 'DÉCRET n° 133-D-83 du 5 septembre 1983' (the index also misread the number)"),
    ("fr:arrêté:128-1993", "1993-02-17", "1983-02-17", f"{IMG}: n° 590-591 (25 May 1983) p.10 'ARRÊTÉ n° 128 du 17 février 1983'"),
    ("fr:arrêté:210-1993", "1993-04-20", "1992-04-20", f"{IMG}: n° 782 (15 May 1992) p.15 'ARRÊTÉ n° 210 du 20 avril 1992'"),
    ("fr:arrêté:580-1976", "1976-10-15", "1970-10-15", f"{IMG}: n° 288-289 (28 Oct 1970) p.13 'ARRETE N° 580 du 15 octobre 1970'"),
    ("fr:arrêté:93-1984", "1984-02-17", "1981-02-17", f"{IMG}: n° 536-537 (25 Feb 1981) p.27 'ARRETE n° 93 du 17 février 1981'"),
]


MAR = {"يناير": 1, "فبراير": 2, "مارس": 3, "ابريل": 4, "أبريل": 4, "إبريل": 4, "مايو": 5, "يونيو": 6, "يوليو": 7, "اغسطس": 8, "أغسطس": 8,
       "غشت": 8, "سبتمبر": 9, "اكتوبر": 10, "أكتوبر": 10, "نوفمبر": 11, "نفمبر": 11, "دجمبر": 12, "ديسمبر": 12}
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
SIG = re.compile(r"حرر\s*(?:ب|في)\s*ا?نواكشوط\s*(?:في|بتاريخ)?\s*:?\s*(\d{1,2})\s+(\S+)\s+(\d{4})")


NEXT_ACT = {"ar": re.compile(r"(?:قانون|أمر\s*قانوني|امر\s*قانوني|مرسوم|مقرر)\s+رقم"),
            "fr": re.compile(r"(?:Loi|Ordonnance|D[ée]cret|Arr[êe]t[ée])\s+n\s*[°o]", re.I)}


def pick(ms, text, ed, parse):
    """The act's own signature among the matches (27 Nov review fix: a text can run on into the next act, whose signature then came
    last; ar:loi:3-2024 got the date of loi 2024-009). One date for all matches: that date. Otherwise the last signature before the
    next act's heading that follows the first signature; no such heading: ambiguous, None."""
    ds = [(m, parse(m)) for m in ms]
    ds = [(m, d) for m, d in ds if d]
    if not ds:
        return None, None
    if len({d for _, d in ds}) == 1:
        return ds[-1][1], ds[-1][0].group(0)
    nxt = NEXT_ACT[ed].search(text, ds[0][0].end())
    if not nxt:
        return None, None
    before = [(m, d) for m, d in ds if m.end() <= nxt.start()]
    return (before[-1][1], before[-1][0].group(0)) if before else (None, None)


def iso(x):
    try:
        return datetime.date.fromisoformat(x) if x else None
    except ValueError:
        return None


def _parse_ar(m):
    mo = MAR.get(m.group(2).strip("،,."))
    try:
        return datetime.date(int(m.group(3)), mo, int(m.group(1))).isoformat() if mo else None
    except ValueError:
        return None


def signature_fixes(c):
    out = []
    for aid, date, ny, pub, text in c.execute(
            "select w.act_id, w.date, w.number_year, i.pub_date, t.text from work w join issue i on i.file = w.file join act_text t using(act_id) "
            "where w.edition = 'ar' and w.type_class in ('décret', 'loi', 'ordonnance') and w.date is not null and w.number_year is not null "
            "and cast(substr(w.date, 1, 4) as int) <> cast(w.number_year as int)").fetchall():
        t = (text or "").translate(DIG)
        d, q = pick(list(SIG.finditer(t)), t, "ar", _parse_ar)
        if d and int(d[:4]) == int(ny) and pub and d <= pub:
            out.append((aid, date, d, f"own signature line: '{q}'"))
    return out


MFR = {m: i + 1 for i, m in enumerate("janvier fevrier mars avril mai juin juillet aout septembre octobre novembre decembre".split())}
SIG_FR = re.compile(r"(?:Fait\s+[àa]\s+Nouakchott,?|(?<![àa]\s)Nouakchott\s*,)\s*le\s+(\d{1,2})\s*(?:er)?\s+([A-Za-zÀ-ÿ]+)\s+(\d{4})", re.I)
SIG_AR2 = re.compile(r"حرر\s*(?:ب|في)?\s*ا?نواكشوط\s*[،,]?\s*(?:في|بتاريخ)?\s*:?\s*(\d{1,2})\s+(\S+)\s+(\d{4})")
OWN_AR = re.compile(r"^\s*(?:قانون|أمر قانوني|امر قانوني)\s+رقم\s*[\d\s/–\-ر.ج]{3,30}(?:صادر|الصادر)\s+(?:في|بتاريخ)")


def _fold(x):
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFD", x.lower()) if unicodedata.category(ch) != "Mn")


def _parse_fr(m):
    mo = MFR.get(_fold(m.group(2)))
    try:
        return datetime.date(int(m.group(3)), mo, int(m.group(1))).isoformat() if mo else None
    except ValueError:
        return None


def _sig(ed, text):
    t = (text or "").translate(DIG)
    return pick(list((SIG_AR2 if ed == "ar" else SIG_FR).finditer(t)), t, ed, _parse_ar if ed == "ar" else _parse_fr)


def _ar_date_words(iso):
    y, m, d = iso.split("-"); names = [k for k, v in MAR.items() if v == int(m)]
    return [rf"0?{int(d)}\s+{n}\s+{y}" for n in names]


def law_fixes(c):
    """Part 3. Returns (changes to make, acts whose own signature conflicts with the other edition: never filled, and undone if filled)."""
    out = []
    rows = c.execute("select w.act_id, w.edition, w.date, w.number_year, i.pub_date, t.text, w.twin_act_id from work w join issue i on i.file = w.file "
                     "join act_text t using(act_id) where w.type_class in ('loi', 'ordonnance') and w.number_year is not null").fetchall()
    sigd = {}
    for aid, ed, date, ny, pub, text, tw in rows:
        d, q = _sig(ed, text)
        if d and iso(pub) and int(d[:4]) == int(ny) and d <= pub and (iso(pub) - iso(d)).days <= 400:
            sigd[aid] = (d, q)
    cur = {a: d for a, d in c.execute("select act_id, date from work")}
    p3old = {a: o for a, o in c.execute("select act_id, old_date from act_date_fix where evidence like '(a)%' or evidence like '(b)%' or evidence like '(c)%'")}
    orig = lambda a: p3old[a] if a in p3old else cur.get(a)
    text_of = {r[0]: r[5] for r in rows}

    def agreement_date(a, d):
        head = (text_of.get(a) or "")[:400].translate(DIG)
        return bool(a and a.startswith("ar:") and d and any(re.search(r"موقع(?:ة)?[^\n]{0,40}?بتاريخ\s*:?\s*" + w, head) for w in _ar_date_words(d)))

    def conflicts(tw, d):
        """27 Nov guard, symmetric: the other edition's own signature (else its date before part 3) is more than 3 days away and is not the
        date of an agreement in its heading. Example: loi 2012-024 signs "28 Mars 2012" in French, "28 فبراير 2012" in Arabic; the text that
        repeals it cites 28 February: filling either side alone could make the status engine ignore that repeal, so neither is filled."""
        r = sigd[tw][0] if tw in sigd else orig(tw) if tw else None
        return bool(iso(r) and iso(d) and abs((iso(r) - iso(d)).days) > 3 and not agreement_date(tw, r))

    bad = set()
    for aid, ed, date, ny, pub, text, tw in rows:
        if aid in sigd:
            d, q = sigd[aid]
            if conflicts(tw, d):
                bad.add(aid); continue
            if date is None:
                out.append((aid, None, d, f"(b) own signature line: '{q}'")); continue
            if ed == "ar" and iso(date) and abs((iso(date) - iso(d)).days) > 3 \
                    and not OWN_AR.search((text or "")[:200].translate(DIG)):
                out.append((aid, date, d, f"(a) own signature line: '{q}'")); continue
        if ed == "ar" and date and tw and agreement_date(aid, date):
            t = sigd.get(tw)
            if t and iso(date) and abs((iso(date) - iso(t[0])).days) > 3:
                out.append((aid, date, t[0], f"(c) heading date is the ratified agreement's; French edition's signature line: '{t[1]}'"))
    return out, bad


def main():
    db = sys.argv[1] if len(sys.argv) > 1 else os.path.join(D, "legal_graph.sqlite")
    c = sqlite3.connect(db)
    c.execute("create table if not exists act_date_fix(act_id, old_date, new_date, evidence, applied)")
    n_work = n_ev = 0
    for aid, old, new, ev in FIXES + signature_fixes(c):
        if c.execute("update work set date=? where act_id=? and date is ?", (new, aid, old)).rowcount:
            n_work += 1
            n_ev += c.execute("update event set date=? where act_id=? and kind='publication' and date is ?", (new, aid, old)).rowcount
            if c.execute("select 1 from act_date_fix where act_id=?", (aid,)).fetchone():
                c.execute("update act_date_fix set new_date=?, evidence=?, applied=? where act_id=?", (new, ev, time.strftime("%Y-%m-%d"), aid))
            else:
                c.execute("insert into act_date_fix values (?,?,?,?,?)", (aid, old, new, ev, time.strftime("%Y-%m-%d")))
    lf, bad = law_fixes(c)
    n_rev = 0
    q_bad = ("select act_id, old_date, new_date from act_date_fix where (evidence like '(a)%' or evidence like '(b)%') and act_id in ("
             + ",".join("?" * len(bad)) + ")")
    for aid, old, new in (c.execute(q_bad, sorted(bad)).fetchall() if bad else []):
        c.execute("update work set date=? where act_id=? and date is ?", (old, aid, new))
        c.execute("update event set date=? where act_id=? and kind='publication' and date is ?", (old, aid, new))
        c.execute("delete from act_date_fix where act_id=?", (aid,)); n_rev += 1
    for aid, old, new, ev in FIXES + signature_fixes(c) + lf:
        w = c.execute("update work set date=? where act_id=? and date is ?", (new, aid, old)).rowcount
        e = c.execute("update event set date=? where act_id=? and kind='publication' and date is ?", (new, aid, old)).rowcount
        if w:
            if c.execute("select 1 from act_date_fix where act_id=?", (aid,)).fetchone():
                c.execute("update act_date_fix set new_date=?, evidence=?, applied=? where act_id=?", (new, ev, time.strftime("%Y-%m-%d"), aid))
            else:
                c.execute("insert into act_date_fix values (?,?,?,?,?)", (aid, old, new, ev, time.strftime("%Y-%m-%d")))
        n_work += w; n_ev += e
    c.commit()
    total = c.execute("select count(*) from act_date_fix").fetchone()[0]
    print(f"act dates corrected now: {n_work} acts, {n_ev} publication events; reverted (conflict with the other edition): {n_rev}; act_date_fix holds {total} rows")


if __name__ == "__main__":
    main()
