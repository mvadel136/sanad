"""Recover ARABIC acts whose heading the act index missed, using their French twin (26 Nov 2026, plan step D9b). Free, no AI, append-only.
Mirror of recover_twins.py (French from Arabic). 3,665 French acts have no Arabic act although the Arabic issue is held; for 540 the
Arabic issue prints a heading line with the same type, number and year.
Rule: a line of the Arabic issue that STARTS with the Arabic type word (مرسوم / قانون / القانون النظامي / مقرر / قرار / أمر قانوني)
followed by the twin's number and year (رقم optional; n-yyyy / yyyy-n / n-yy), and a title word on that line or within the next 4
(يقضي، يتضمن، يحدد، يتعلق، ينشئ، يمنح، يعين، يرخص، يعدل، يلغي، يكمل، يسمح، القاضي، المتضمن، المتعلق ...); "بناء على" lines are never headings.
Date: "بتاريخ <date>" or "صادر في <date>" of the heading (act_index.parse_date, "ar"), else the French twin's date. Text and articles as in
recover_twins.py (Arabic article pattern AR4). Writes only new rows; the French work's twin_act_id is set. Idempotent.
Usage: python3 recover_twins_ar.py [legal_graph.sqlite] [--dry] [--show N]
"""
import collections, os, re, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import legal_graph as LG
from act_index import heading_lines, parse_date
from fix_articles_2026_11_26 import AR4, art_no

D = LG.D
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
TASH = re.compile("[\u064B-\u0652\u0640]")
ARW = {"décret": "مرسوم", "loi": "(?:القانون النظامي|قانون نظامي|قانون)", "arrêté": "(?:مقرر|قرار)", "ordonnance": "(?:أمر قانوني|الأمر القانوني|أمر)",
       "décision": "(?:قرار|مقرر)"}
TITLEW = re.compile(r"(يقضي|يتضمن|يحدد|يتعلق|ينشئ|يمنح|يعين|يرخص|يعدل|يلغي|يكمل|يسمح|يقرر|يحمل|يأذن|ينظم|يجيز|يصادق|يكلف|يخول|القاضي|المتضمن|المتعلق|المحدد|المنشئ|المعدل)")
STOP_TITLE = re.compile(r"^\s*(?:ال)?(?:مادة|المادة)|^\s*بناء\s+على|^\s*إن\s+رئيس|^\s*إن\s+الوزير|^\s*إن\s+الجمعية|^\s*يرسم|^\s*يقرر\s*[:.]|^\s*رئيس\s+الجمهورية")
NEXT_HEAD = re.compile(r"^\s*(?:(?:مرسوم|قانون|القانون النظامي|مقرر|قرار|أمر قانوني|الأمر القانوني)\s*(?:رقم)?\s*:?\s*\d{1,5}\s*[-/.–]\s*\d{2,4}"
                       r"|(?:مرسوم|قانون|مقرر|قرار|أمر)\s+(?:وزاري\s+)?(?:مشترك\s+)?رقم\s*:?\s*\d)")
PREAMBLE = re.compile(r"^\s*(?:بناء\s+على|إن\s+الجمعية\s+الوطنية|إن\s+رئيس\s+الجمهورية\s+يصدر|بعد\s+مصادقة|.{0,20}نصه\s+ما\s+يلي)")
DATE = re.compile(r"(?:بتاريخ|صادر\s+في|الصادر\s+في|المؤرخ\s+في)\s*(\d{1,2}\s*[/.\-]\s*\d{1,2}\s*[/.\-]\s*\d{2,4}|\d{1,2}\s+\S+\s+\d{4})")


HMARK = re.compile(r"(?:صادر\s+بتاريخ|صادر\s+في|بتاريخ)\s*:?\s*")


def heading_date(text):
    """The act's own date in an Arabic heading (heading line + next line), or None. Accepts 2002/4/17, 17/4/2002, 21يونيو2011, فاتح."""
    text = (text or "").replace("ى", "ي")
    m, t = HMARK.search(text), TITLEW.search(text)
    if not m or (t and t.start() < m.start()):
        return None
    s = re.sub(r"^\s*فاتح", "1 ", text[m.end():m.end() + 40])
    s = re.sub(r"(?<=\d)(?=[^\d\s/.\-–])|(?<=[^\d\s/.\-–])(?=\d)", " ", s)
    ymd = re.match(r"\s*((?:19|20)\d{2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{1,2})(?!\d)", s)
    return parse_date(f"{ymd.group(3)}/{ymd.group(2)}/{ymd.group(1)}" if ymd else s, "ar")


def days_apart(a, b):
    import datetime
    try:
        return abs((datetime.date.fromisoformat(a) - datetime.date.fromisoformat(b)).days)
    except (TypeError, ValueError):
        return None


def num_pat(n, y):
    n, y = str(int(n)), str(y)
    return rf"(?:رقم|ر)?\s*:?\s*(?:0*{n}\s*[-/.–]\s*(?:{y}|{y[2:]})|{y}\s*[-/.–]\s*0*{n})(?!\d)"


def main():
    args = sys.argv[1:]
    show = int(args[args.index("--show") + 1]) if "--show" in args else 0
    if "--show" in args:
        del args[args.index("--show"):args.index("--show") + 2]
    dry = "--dry" in args
    db = next((a for a in args if not a.startswith("--")), os.path.join(D, "legal_graph.sqlite"))
    c = sqlite3.connect(db)
    G = sqlite3.connect(f"file:{os.path.join(D, 'gazette.sqlite')}?mode=ro", uri=True)
    works = c.execute("select act_id, edition, type_class, number, number_year, date, title, file, page, issue, text_source from work").fetchall()
    have = {(w[1], w[2], str(w[3]), str(w[4])) for w in works}
    cache, stats, shown = {}, collections.Counter(), 0
    new_work, new_text, new_art, twin_upd, conflicts = [], [], [], [], []
    for aid, ed, tc, n, y, d, ti, f, p, iss, ts in works:
        if ed != "fr" or tc not in ARW or not str(n).isdigit() or not str(y).isdigit() or ("ar", tc, str(int(n)), str(y)) in have:
            continue
        fa = f.replace(".pdf", "-ar.pdf")
        if fa not in cache:
            cache.clear() if len(cache) > 30 else None
            cache[fa] = {pg: ([TASH.sub("", l).translate(DIG) if l else l for l in heading_lines(t or "")], src)
                         for pg, t, src in G.execute("select page, text, text_source from page where file=? order by page", (fa,))}
        P = cache[fa]
        if not P:
            stats["arabic issue not held"] += 1; continue
        head = re.compile(rf"^\s*{ARW[tc]}\s*{num_pat(n, y)}")
        found = None
        for pg in sorted(P):
            Lp = P[pg][0]
            for i, l in enumerate(Lp):
                if l and head.match(l) and (TITLEW.search(l) or any(TITLEW.search(x or "") for x in Lp[i + 1:i + 5])):
                    found = (pg, i); break
            if found:
                break
        if not found:
            stats["no heading line"] += 1; continue
        pg0, i0 = found
        Lp = P[pg0][0]; hl = Lp[i0]
        hd = heading_date(hl + " " + " ".join(x or "" for x in Lp[i0 + 1:i0 + 2]))
        date, date_src = (d, "french twin") if d else ((hd, "ar heading") if hd else (None, None))
        if d and hd and (days_apart(d, hd) or 0) > 3:
            stats["ar heading date differs from the french twin (french kept)"] += 1
            conflicts.append((aid, d, hd, f"{fa} p.{pg0}", hl[:100]))
        tparts = [hl] + [x.strip() for x in Lp[i0 + 1:i0 + 5] if x]
        cut = next((k for k, x in enumerate(tparts) if k and STOP_TITLE.match(x)), len(tparts))
        title = re.sub(r"\s+", " ", " ".join(tparts[:cut])).strip()
        tm = TITLEW.search(title)
        title = title[tm.start():][:400] if tm else title[:400]
        lines, seen1 = [], False
        for q in sorted(x for x in P if pg0 <= x <= pg0 + 30):
            Lq = P[q][0]
            stop = False
            for j, l in enumerate(Lq[(i0 + 1) if q == pg0 else 0:]):
                if not l:
                    continue
                if NEXT_HEAD.match(l) and len(l) < 200 and not (q == pg0 and j < 4):
                    stop = True; break
                if len(l) < 140 and (LG.BOUND.match(l) or (LG._ISSUER.match(l) and any(LG.ACTWORD.match(x) for x in Lq[j + 1:j + 6] if x))):
                    stop = True; break
                m = AR4.match(l)
                if m and art_no(m, "ar") == 1 and not m.group(2):
                    if seen1:
                        stop = True; break
                    seen1 = True
                if seen1 and PREAMBLE.match(l):
                    stop = True; break
                lines.append((q, l))
            if stop:
                break
        arts, cur = [], None
        for q, l in lines:
            m = AR4.match(l)
            if m:
                if cur:
                    arts.append(cur)
                cur = [None, art_no(m, "ar"), m.group(0).strip(), q, [l]]
            elif cur:
                cur[4].append(l)
        if cur:
            arts.append(cur)
        if not arts:
            stats["heading found, no article"] += 1; continue
        nid = f"ar:{tc}:{int(n)}-{y}"
        text = hl + "\n" + "\n".join(l for _, l in lines)
        if date_src == "french twin":
            stats["date from the French twin"] += 1
        new_work.append((nid, "ar", tc, str(int(n)), str(y), date, title, fa, pg0, iss, P[pg0][1], aid))
        new_text.append((nid, pg0, lines[-1][0] if lines else pg0, len(text), text))
        new_art += [(nid, a[1], a[2], a[3], "\n".join(a[4])[:8000]) for a in arts]
        twin_upd.append((nid, aid)); stats["recovered"] += 1; stats["articles"] += len(arts)
        have.add(("ar", tc, str(int(n)), str(y)))
        if shown < show:
            shown += 1
            print(f"--- {aid} -> {nid} | {fa} p.{pg0} | date {date} ({date_src}) | {len(arts)} articles\n    heading: {hl[:120]}\n    title: {title[:160]}\n    last line: {lines[-1][1][:100] if lines else ''}")
    print(dict(stats))
    for cf in conflicts:
        print("date conflict (french kept):", cf)
    if not dry and new_work:
        c.executemany("insert into work values (?,?,?,?,?,?,?,?,?,?,?,?)", new_work)
        c.executemany("insert into act_text values (?,?,?,?,?)", new_text)
        c.executemany("insert into article values (?,?,?,?,?)", new_art)
        c.executemany("update work set twin_act_id=? where act_id=?", twin_upd)
        c.commit()
    print(f"Arabic acts recovered: {len(new_work)}, articles appended: {len(new_art)}{' (dry run)' if dry else ''} -> {db}")


if __name__ == "__main__":
    main()
