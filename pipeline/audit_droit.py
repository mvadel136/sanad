"""Plan task 9: "Audit du droit" — candidate defects in the Journal officiel itself. Free, offline, rules only.
Each check produces CANDIDATES for a human (never a verdict). Precision is measured on a hand-checked sample before any check is
published (threshold 80%). Checks:
  C1 fr_ar_date     an act linked FR<->AR (same type, number, year) carries a different date in the two editions
  C2 cites_repealed a text cites in its visas ("Vu …", "بناء على / بمقتضى …") an act that was EXPRESSLY repealed before the citing act's date
  C4 dup_number     the same edition, type, number and year is used for acts with different dates (> 31 days apart) and different titles
  C5 chronology     the act's own date is AFTER the year of the JO issue that publishes it, or more than 5 years before it
  C6 hierarchy      a lower-ranking text (arrêté, décision) says it amends / repeals a higher one (décret, loi, ordonnance):
                    Constitution > treaty > organic law > law / ordonnance > décret > arrêté > décision (RESEARCH-LEGAL-RAG §1)
Output: 08-journal-officiel-texte/audit.sqlite (table candidate) + ige-detachement/.../04-analyse/AUDIT-DU-DROIT.md (counts + examples)
Usage: ~/venvs/general/bin/python -I audit_droit.py
"""
import collections, json, os, re, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from act_index import REF, REF_CLASS, split_num, DIG

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
OUT_MD = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/04-analyse/AUDIT-DU-DROIT.md")
VISA = re.compile(r"^\s*(?:[-–•]\s*)?(?:vu\b|بناء على|بمقتضى|وبناء على|وبمقتضى|و\s*بناء على)", re.I)


def issue_year(f):
    m = re.search(r"jo-+(\d{4})", f); return int(m.group(1)) if m else None


def main():
    A = sqlite3.connect(f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro", uri=True)
    G = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True)
    cands = []
    for tc, num, yr, fr, ar, dfr, dar in A.execute("select type_class, number, number_year, act_id_fr, act_id_ar, date_fr, date_ar from twin where same_date=0 and date_fr is not null and date_ar is not null"):
        a, b = dfr.split("-"), dar.split("-")
        diff = "+".join(k for k, x, y in zip(("year", "month", "day"), a, b) if x != y)
        ffr = A.execute("select file, page from act where act_id=?", (fr,)).fetchone(); far = A.execute("select file, page from act where act_id=?", (ar,)).fetchone()
        if ffr[0].replace(".pdf", "") != far[0].replace("-ar.pdf", ""):
            continue
        cands.append(("C1_fr_ar_date", f"{tc} {num}-{yr}", f"FR {dfr} / AR {dar} ({diff})", f"{ffr[0]} p.{ffr[1]}", f"{far[0]} p.{far[1]}"))
    repealed = {}
    for tc, tn, ty, d, src, art, conf in G.execute("select target_class, target_number, target_year, date, act_id, target_article, confidence from event "
                                                   "where kind='repeals' and target_article is null and date is not null and confidence >= 0.66"):
        k = (tc, tn, ty)
        if k not in repealed or d < repealed[k][0]:
            repealed[k] = (d, src)
    for aid, date, text in G.execute("select w.act_id, w.date, t.text from work w join act_text t using(act_id) where w.date is not null"):
        for line in text.split("\n"):
            if not VISA.match(line):
                continue
            for m in REF.finditer(line.translate(DIG)):
                n, y, _ = split_num(m.group(2), None)
                parts = [x for x in re.split(r"\s*[-–/.]\s*", m.group(2).strip()) if x]
                if y is None and len(parts) == 2 and all(x.isdigit() for x in parts):
                    a_, b_ = parts
                    if len(a_) == 2 and len(b_) >= 2:
                        y, n = ("19" if int(a_) > 40 else "20") + a_, b_.lstrip("0") or "0"
                    elif len(b_) == 2:
                        y, n = ("19" if int(b_) > 40 else "20") + b_, a_.lstrip("0") or "0"
                k = (REF_CLASS.get(m.group(1).lower(), m.group(1).lower()), n, y)
                if y and k in repealed and repealed[k][0] < date and repealed[k][1] != aid:
                    f = G.execute("select file, page from work where act_id=?", (aid,)).fetchone()
                    cands.append(("C2_cites_repealed", aid.split(":", 1)[1] + f" ({date})", f"vise {k[0]} {k[1]}-{k[2]}, abrogé le {repealed[k][0]} par {repealed[k][1].split(':', 1)[1]}",
                                  f"{f[0]} p.{f[1]}", line.strip()[:200]))
    g = collections.defaultdict(list)
    for e, tc, num, yr, date, title, f, p in A.execute("select edition, type_class, number, number_year, date, title, file, page from occurrence where in_contents=0 and date is not null and number_year is not null"):
        g[(e, tc, num, yr)].append((date, title, f, p))
    from datetime import date as _d
    for k, L in g.items():
        ds = sorted({x[0] for x in L})
        if len(ds) > 1:
            d0, d1 = _d.fromisoformat(ds[0]), _d.fromisoformat(ds[-1])
            t0 = next(x for x in L if x[0] == ds[0]); t1 = next(x for x in L if x[0] == ds[-1])
            if (d1 - d0).days > 31 and t0[1][:40].lower() != t1[1][:40].lower():
                cands.append(("C4_dup_number", f"{k[0]} {k[1]} {k[2]}-{k[3]}", f"{ds[0]} « {t0[1][:80]} » / {ds[-1]} « {t1[1][:80]} »", f"{t0[2]} p.{t0[3]}", f"{t1[2]} p.{t1[3]}"))
    for aid, date, f, p in A.execute("select act_id, date, file, page from act where date is not null"):
        iy = issue_year(f); y = int(date[:4])
        if iy and (y > iy or y < iy - 5):
            cands.append(("C5_chronology", aid.split(":", 1)[1], f"date {date}, JO de {iy}", f"{f} p.{p}", ""))
    RANK = {"loi": 3, "ordonnance": 3, "décret": 2, "arrêté": 1, "décision": 0}
    for aid, kind, tc, tn, ty, art, src, conf in G.execute("select act_id, kind, target_class, target_number, target_year, target_article, source, confidence "
                                                          "from event where method='sonnet-article' and confidence >= 0.66"):
        stc = aid.split(":")[1]
        mq = re.search(r'"quote": "(.*)', src or "", re.S); qq = re.sub(r"(?:\\n|\s)+", " ", mq.group(1)) if mq else ""
        SELF = {"décret": r"présent décret|هذا المرسوم|^\W*d[ée]cret\s+n|^\W*مرسوم\s+رقم",
                "loi": r"présente loi|هذا القانون|^\W*loi\s+n|^\W*قانون\s+رقم",
                "ordonnance": r"présente ordonnance|هذا الأمر القانوني|^\W*ordonnance\s+n|^\W*أمر\s+قانوني"}
        claimed = next((t for t, rx in SELF.items() if re.search(rx, qq, re.I)), None)
        if claimed and RANK.get(claimed, 0) > RANK.get(stc, 0):
            continue
        if stc in RANK and tc in RANK and RANK[stc] < RANK[tc] and not aid.endswith("-None"):
            f = G.execute("select file, page from work where act_id=?", (aid,)).fetchone()
            q = qq
            cands.append(("C6_hierarchy", aid.split(":", 1)[1], f"{stc} {kind} {tc} {tn}-{ty}" + (f" art. {art}" if art else ""), f"{f[0]} p.{f[1]}" if f else "", q[:200]))
    db = os.path.join(D, "audit.sqlite")
    if os.path.exists(db):
        os.replace(db, db + ".prev")
    c = sqlite3.connect(db); c.execute("create table candidate(check_id, subject, detail, where1, where2)")
    c.executemany("insert into candidate values (?,?,?,?,?)", cands); c.commit()
    cnt = collections.Counter(x[0] for x in cands)
    print(dict(cnt))
    import random; random.seed(1)
    with open(OUT_MD, "w") as fo:
        fo.write("# Audit du droit : candidate defects in the Journal officiel (generated by audit_droit.py)\n\n"
                 "Candidates for a human check, not verdicts. A check is shown as reliable only after its precision is measured on a hand-checked sample.\n\n")
        for k in sorted(cnt):
            fo.write(f"## {k}: {cnt[k]} candidates\n\n")
            for x in random.sample([y for y in cands if y[0] == k], min(12, cnt[k])):
                fo.write(f"- {x[1]} — {x[2]} — {x[3]}" + (f" / {x[4]}" if x[4] else "") + "\n")
            fo.write("\n")
    print("->", OUT_MD)


if __name__ == "__main__":
    main()
