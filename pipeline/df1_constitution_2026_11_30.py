"""DF1 (30 Nov 2026): "the Constitution of Mauritania on a date D" (KNOWN-TRAPS T7; expert-review-2026-11-30/legal-history.md issue 1).
Free, rules only, no model call. A POST-STEP on legal_graph.sqlite (like fix_articles_2026_11_26.py): it APPENDS rows, never renumbers or
deletes an article (article rowid = meaning-search vector id). Run it after the last step that appends articles (fill_event_dates.py in
stage_rebuild.sh), then article_index.py and citation_graph.py.

What it adds (sources: the page store only; the AR consolidated text from df1-constitution-ar-text.json, see df1_ar_merge.py):
  works   fr:constitution:1991-2017 / ar:constitution:1991-2017  the SGG consolidated Constitution (Constitution.pdf / Constitution_A.pdf,
                                                                 June 2023 edition; lists the four revisions, last one 15 Aug 2017):
                                                                 date = 2017-08-15 = first day of the wording it carries
          fr:loi:21-2017 / ar:loi:21-2017   loi constitutionnelle référendaire 2017-021 (art. 8, flag), JO 1393 bis p. 2
          fr:loi:22-2017 / ar:loi:22-2017   loi constitutionnelle référendaire 2017-022 (Senate removed, 33 articles), JO 1393 bis p. 2-11
          ar:loi:14-2006                    Arabic edition of loi constitutionnelle 2006-014 (JO 1122 AR p. 3-5), twin of fr:loi:14-2006
  articles of those 7 works (appended), act_text, publication events, twin links (both ways)
  events  54 article-level changes of (ordonnance, 22, 1991): amends / completes / repeals with target_article, each with the quote of
          the revision law and its date (2006 law: in force at the President's investiture, 19 Apr 2007; 2012 and 2017 laws: their date)
  table   df1_constitution: which work is which version of the Constitution, valid from / to, source file, SHA-256, URL, date read
  acts.sqlite act + act_fts (title search; line NULL so legal_graph.py never builds them twice), categories.sqlite act_domain/act_kind.
Ids keep the invariant act_id == edition:type_class:number-year (build_network.py asserts it; web/how.js parseId). The consolidated text
is NOT keyed (ordonnance, 22, 1991): that key would make undated citations of 91-022 ambiguous in citation_graph.resolve.
Idempotent: a second run finds df1_constitution filled and changes nothing.
Usage: ~/venvs/general/bin/python -I df1_constitution_2026_11_30.py [data dir] [--dry]     (data dir default: $SANAD_DATA or live)
"""
import json, os, re, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import legal_graph as LG

AR_TEXT = os.path.join(HERE, "df1-constitution-ar-text.json")
METHOD = "df1 hand-listed from the revision law (30 Nov 2026)"
ORD = "|".join(sorted(LG.AR_ORD, key=len, reverse=True))
FR_H = re.compile(r"^[«\"“\s]*(?:article|art\b)\s*[:.]?\s*(premier|1\s*er|\d{1,3})\s*(?:([:.\-–—])\s*)?(\(\s*nouveau\s*\)|\{\s*nouveau\s*\}|nouveau)?\s*([:.\-–—]|$)?", re.I)
AR_H = re.compile(r"^[«\"“\s]*(?:ال)?مادة\s*[(\s:]*(" + ORD + r"|\d{1,3})\s*\)?\s*(?:([:.\-–—])\s*)?(\(?\s*[-–]?\s*جديدة\s*\)?\"?)?\s*(?:\)\s*)?([:.\-–—]|$)?")
DROP = re.compile(r"^(?:Page \d+ sur \d+|\d+ sur \d+\s*Page|_{5,}|ـ{5,}|-{8,}|\d{3,4}\s*(?:Bis|bis|BIS|مكرر)?|Journal Off\w* de la R.publique.*|"
                  r"الجريدة الرسمية للجمهورية الإسلامية الموريتانية.*)$")
SECTION = re.compile(r"^(?:TITRE\b|PREAMBULE|PRÉAMBULE|الباب\b|الديباجة)")

C_FR, C_AR = "fr:constitution:1991-2017", "ar:constitution:1991-2017"
URL_FR = "https://www.primature.gov.mr/sites/default/files/2021-05/Constitution_consolidefr.pdf"
URL_AR = "https://primature.gov.mr/sites/default/files/2023-06/laconstitution_consolid%C3%A9e_ar.pdf"
J17, J17A, J06A = "mauritanie-jo-2017-1393-bis.pdf", "mauritanie-jo-2017-1393-bis-ar.pdf", "mauritanie-jo-2006-1122-ar.pdf"
WORKS = [
    (C_FR, "fr", "constitution", "1991", "2017", "2017-08-15",
     "Constitution de la République Islamique de Mauritanie promulguée par l'ordonnance n° 91-022 du 20 juillet 1991, et révisée par les lois "
     "constitutionnelles n° 2006-014 du 12 juillet 2006, n° 2012-015 du 20 mars 2012, et les lois constitutionnelles référendaires n° 2017-021 "
     "et n° 2017-022 du 15 août 2017 (texte consolidé du Secrétariat Général du Gouvernement ; rédaction en vigueur depuis le 15 août 2017)",
     "Constitution.pdf", 1, 25, None, None, None, "pdf_native", True, C_AR),
    (C_AR, "ar", "constitution", "1991", "2017", "2017-08-15",
     "دستور الجمهورية الإسلامية الموريتانية الصادر بموجب الأمر القانوني رقم 91-022 بتاريخ 20 يوليو 1991، والمراجع بموجب القانون الدستوري رقم "
     "2006-014 والقانون الدستوري رقم 2012-015 والقانونين الدستوريين الاستفتائيين رقم 2017-021 و2017-022 الصادرين بتاريخ 15 أغسطس 2017 "
     "(نص موحد صادر عن الأمانة العامة للحكومة؛ الصيغة السارية منذ 15 أغسطس 2017)",
     "Constitution_A.pdf", 1, 24, None, None, None, "pdf_native_ar+tesseract-ara (df1_ar_merge.py)", True, C_FR),
    ("fr:loi:21-2017", "fr", "loi", "21", "2017", "2017-08-15",
     "portant révision de l'article 8 de la Constitution du 20 juillet 1991 (loi constitutionnelle référendaire n° 2017-021/P.R)",
     J17, 2, 2, (2, r"^Loi$", 1), (2, r"^Loi$", 1, False), "1393-bis", "pdf_native", False, "ar:loi:21-2017"),
    ("fr:loi:22-2017", "fr", "loi", "22", "2017", "2017-08-15",
     "portant révision de certaines dispositions de la Constitution du 20 juillet 1991 (loi constitutionnelle référendaire n° 2017-022/P.R)",
     J17, 2, 11, (2, r"^Loi$", 2), (11, r"HADEMINE", 1, True), "1393-bis", "pdf_native", False, "ar:loi:22-2017"),
    ("ar:loi:21-2017", "ar", "loi", "21", "2017", "2017-08-15", "يتضمن مراجعة المادة 8 من دستور 20 يوليو 1991 (قانون دستوري استفتائي رقم 2017-021)",
     J17A, 2, 2, (2, r"^قانون دستوري استفتائي", 1), (2, r"^قانون دستوري استفتائي", 1, False), "1393-bis", "gpt-6.2-sol", False, "fr:loi:21-2017"),
    ("ar:loi:22-2017", "ar", "loi", "22", "2017", "2017-08-15", "يتضمن مراجعة بعض أحكام دستور 20 يوليو 1991 (قانون دستوري استفتائي رقم 2017-022)",
     J17A, 2, 8, (2, r"^قانون دستوري استفتائي", 2), (8, r"^المجلس الدستوري$", 1, False), "1393-bis", "gpt-6.2-sol", False, "fr:loi:22-2017"),
    ("ar:loi:14-2006", "ar", "loi", "14", "2006", "2006-07-12",
     "يقضي بإعادة العمل بدستور 20 يوليو 1991 بصفته دستورا للدولة ويعدل بعض ترتيباته (القانون الدستوري رقم 2006-014)",
     J06A, 3, 5, (3, r"^القانون الدستوري رقم 2006", 1), (5, r"أعل ولد محمد فال", 1, True), "1122", "gpt-6.2-sol", False, "fr:loi:14-2006"),
]
EFF06 = ("2007-04-19", "in force at the end of the transition (art. 4) = investiture of the elected President (ord. const. 2007-016 art. 3, "
         "JO 1144 p. 13); investiture on 19 April 2007 (ord. const. 2008-002 art. 2, JO 1173 p. 3)")
CHANGES = [
    ("fr:loi:14-2006", EFF06[0], EFF06[1],
     [(n, "amends", 2, n) for n in (26, 27, 28, 29, 99)] + [(102, "amends", 3, None), (103, "repeals", 3, None), (104, "repeals", 3, None)]),
    ("fr:loi:15-2012", "2012-03-20", "art. 42, 52 and 68 (nouveaux): from the proclamation of the final results of the next legislative elections "
     "(art. 14 of the law; 2013 elections, day not verified)",
     [("préambule", "completes", 2, None), (2, "amends", 3, 2), (3, "completes", 4, None), (13, "amends", 5, 13), (19, "completes", 6, None)]
     + [(n, "amends", i, n) for n, i in ((42, 7), (52, 8), (68, 9), (81, 10), (89, 11), (96, 12), (97, 13))]),
    ("fr:loi:21-2017", "2017-08-15", "", [(8, "amends", 1, 8)]),
    ("fr:loi:22-2017", "2017-08-15", "Senate removed (art. 1); transitional art. 7-9",
     [(n, "repeals" if n in (63, 66) else "amends", 1, n) for n in (29, 31, 39, 40, 41, 46, 47, 48, 50, 51, 54, 55, 61, 63, 64, 65, 66, 67, 68,
                                                                   69, 75, 79, 81, 84, 92, 93, 99, 101)]
     + [(n, "amends", i, n) for n, i in ((86, 2), (94, 3), (95, 4), (96, 5), (98, 6))]),
]


def art_no(m, fr):
    x = m.group(1).replace(" ", "").lower()
    if fr:
        return 1 if x in ("premier", "1er") else int(x)
    return LG.AR_ORD.get(m.group(1)) or (int(x) if x.isdigit() else None)


def heading(line, lang):
    l = line.translate(LG.DIGT)
    for rx, fr in ((FR_H, True), (AR_H, False)) if lang == "fr" else ((AR_H, False), (FR_H, True)):
        m = rx.match(l)
        if m and (m.group(2) or m.group(3) or m.group(4) is not None):
            n = art_no(m, fr)
            if n is not None:
                return n, m.group(0).strip(), bool(m.group(3))
    return None


def split_articles(lines, lang, monotonic):
    """lines: [(page, line)] -> lead lines, [[art_no, label, page, [lines]]]. monotonic: a heading counts only if it is the next number."""
    lead, arts, cur, last = [], [], None, 0
    for pg, l in lines:
        h = heading(l, lang)
        if h and monotonic and h[0] != last + 1:
            h = None
        if h:
            if cur:
                arts.append(cur)
            cur = [h[0], h[1], pg, [l]]; last = h[0]
        elif SECTION.match(l.strip()):
            continue
        elif cur:
            cur[3].append(l)
        else:
            lead.append(l)
    if cur:
        arts.append(cur)
    return lead, arts


def page_lines(G, f, p0, p1, start, end, ar_pages=None):
    """start = (page, regex, nth match); end = (page, regex, nth match after the start, inclusive?)"""
    out = []
    for p in range(p0, p1 + 1):
        t = ar_pages[str(p)] if ar_pages else G.execute("select text from page where file=? and page=?", (f, p)).fetchone()[0]
        L = t.split("\n")
        a, b = 0, len(L)
        if start and start[0] == p:
            a = [i for i, l in enumerate(L) if re.search(start[1], l.strip())][start[2] - 1]
        if end and end[0] == p:
            hits = [i for i, l in enumerate(L) if re.search(end[1], l.strip()) and i > (a if start and start[0] == p else -1)]
            b = hits[end[2] - 1] + (1 if end[3] else 0)
        out += [(p, l.strip()) for l in L[a:b] if l.strip() and not DROP.match(l.strip())]
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    D = args[0] if args else LG.D
    dry = "--dry" in sys.argv
    c = sqlite3.connect(os.path.join(D, "legal_graph.sqlite"))
    if c.execute("select 1 from sqlite_master where name='df1_constitution'").fetchone() and c.execute("select count(*) from df1_constitution").fetchone()[0]:
        print("DF1 already applied (df1_constitution is filled): nothing to do"); return
    G = sqlite3.connect(f"file:{os.path.join(D, 'gazette.sqlite')}?mode=ro", uri=True)
    arj = json.load(open(AR_TEXT, encoding="utf-8"))
    for w in WORKS:
        if c.execute("select 1 from work where act_id=?", (w[0],)).fetchone():
            sys.exit(f"{w[0]} already in work but df1_constitution is empty: stop (inspect by hand)")
    built = []
    for (aid, ed, tc, num, yr, date, title, f, p0, p1, start, end, issue, tsrc, mono, twin) in WORKS:
        lines = page_lines(G, f, p0, p1, start, end, arj["pages"] if aid == C_AR else None)
        lead, arts = split_articles(lines, ed, mono)
        text = "\n".join(l for _, l in lines)
        built.append((aid, ed, tc, num, yr, date, title, f, p0, issue, tsrc, twin, lines, arts, text))
        nos = [a[0] for a in arts]
        print(f"{aid}: {len(arts)} articles, pages {lines[0][0]}-{lines[-1][0]}, {len(text)} chars; numbers {nos[:12]}{' …' if len(nos) > 12 else ''}"
              f"{' last ' + str(nos[-1]) if nos else ''}")
    cons = {b[0]: [a[0] for a in b[13]] for b in built if b[2] == "constitution"}
    for k, nos in cons.items():
        assert nos == sorted(set(nos)) and nos[0] == 1 and nos[-1] == 102 and 103 not in nos, (k, nos)
    events = []
    arts_of = {b[0]: b[13] for b in built}
    for law, date, note, rows in CHANGES:
        la = arts_of.get(law) or [[r[0], r[1], r[2], r[3].split("\n")] for r in c.execute("select art_no, label, page, text from article where act_id=? order by rowid", (law,))]
        for tgt, kind, intro, quoted in rows:
            it = next(("\n".join(a[3]) for a in la if a[0] == intro and "nouveau" not in a[1].lower()), "")
            qt = next(("\n".join(a[3]) for a in la if quoted is not None and a[0] == quoted and (re.search(r"nouveau|جديدة", a[1], re.I) or a[3][0].lstrip().startswith("«"))), "")
            if law == "fr:loi:22-2017" and intro == 1:
                it = re.split(r"(?<=suit:)", re.sub(r"\s+", " ", it), maxsplit=1)[0][:200]
            q = re.sub(r"\s+", " ", (it[:220] + (" … " + qt[:300] if qt else ""))).strip()
            assert q, (law, tgt)
            events.append((kind, law, "ordonnance", "22", "1991", str(tgt), date,
                           json.dumps({"quote": q[:470], "note": note[:110]} if note else {"quote": q[:560]}, ensure_ascii=False)[:600], 1.0, METHOD, "1991-07-20"))
    print(f"events: {len(events)} ({', '.join(f'{k} {sum(e[0] == k for e in events)}' for k in ('amends', 'completes', 'repeals'))}); "
          f"target articles: {len({e[5] for e in events if e[5] != 'préambule'})}")
    if dry:
        print("dry run: nothing written"); return
    c.execute("create table if not exists df1_constitution(act_id primary key, role, base_act_id, valid_from, valid_to, source_file, source_pages,"
              " source_sha256, source_url, date_read, note)")
    first_new = c.execute("select max(rowid) from article").fetchone()[0] + 1
    for (aid, ed, tc, num, yr, date, title, f, p0, issue, tsrc, twin, lines, arts, text) in built:
        c.execute("insert into work values (?,?,?,?,?,?,?,?,?,?,?,?)", (aid, ed, tc, num, yr, date, title, f, p0, issue, tsrc, twin))
        c.execute("insert into act_text values (?,?,?,?,?)", (aid, lines[0][0], lines[-1][0], len(text), text))
        c.executemany("insert into article values (?,?,?,?,?)", [(aid, a[0], a[1], a[2], "\n".join(a[3])[:8000]) for a in arts])
        if not c.execute("select 1 from event where kind='publication' and act_id=?", (aid,)).fetchone():
            c.execute("insert into event values (?,?,?,?,?,?,?,?,?,?,?)", ("publication", aid, None, None, None, None, date, f"{f} p.{p0}", 1.0, METHOD, None))
    c.execute("update work set twin_act_id='ar:loi:14-2006' where act_id='fr:loi:14-2006'")
    c.executemany("insert into event values (?,?,?,?,?,?,?,?,?,?,?)", events)
    sha = {f: s for f, s in G.execute("select distinct file, sha256 from page where file in ('Constitution.pdf','Constitution_A.pdf',?,?,?)", (J17, J17A, J06A))}
    meta = [(C_FR, "consolidated", "fr:ordonnance:22-1991", "2017-08-15", None, "Constitution.pdf", "1-25", sha.get("Constitution.pdf"), URL_FR,
             "2026-11-30", "SGG edition of 1 June 2023 (PDF metadata); the May 2021 PDF at the URL differs only in 3 typographic words (art. 14, 67)"),
            (C_AR, "consolidated", "ar:ordonnance:22-1991", "2017-08-15", None, "Constitution_A.pdf", "1-24", sha.get("Constitution_A.pdf"), URL_AR,
             "2026-11-30", "byte-identical to the URL; text = layer + local OCR merge (df1_ar_merge.py)")]
    meta += [(b[0], "revision", "fr:ordonnance:22-1991", (EFF06[0] if b[0].endswith("14-2006") else b[5]), None, b[7], f"{b[12][0][0]}-{b[12][-1][0]}",
              sha.get(b[7]), None, "2026-11-30", "") for b in built if b[2] == "loi"]
    meta += [("fr:ordonnance:22-1991", "original", None, "1991-07-20", None, "mauritanie-jo-1991-763.pdf", None, None, None, "2026-11-30",
              "48 of its articles changed by the four revisions (events method 'df1 …'); wording valid for each article until its first change")]
    c.executemany("insert into df1_constitution values (?,?,?,?,?,?,?,?,?,?,?)", meta)
    c.commit()
    last_new = c.execute("select max(rowid) from article").fetchone()[0]
    A = sqlite3.connect(os.path.join(D, "acts.sqlite"))
    for b in built:
        if not A.execute("select 1 from act where act_id=?", (b[0],)).fetchone():
            A.execute("insert into act values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7], b[8], b[9], b[10], 0, None,
                                                                                 "Autre / non classé", None))
            A.execute("insert into act_fts(title, act_id) values (?,?)", (b[6], b[0]))
    A.commit()
    K = sqlite3.connect(os.path.join(D, "categories.sqlite"))
    for b in built:
        if not K.execute("select 1 from act_domain where act_id=?", (b[0],)).fetchone():
            K.execute("insert into act_domain values (?,?,?,?)", (b[0], "political_institutions", 1, "df1"))
        K.execute("insert or ignore into act_kind values (?,?)", (b[0], "normative"))
    K.commit()
    print(f"written: 7 works, articles rowid {first_new}-{last_new} ({last_new - first_new + 1}), {len(events)} events, df1_constitution {len(meta)} rows -> {D}")


if __name__ == "__main__":
    main()
