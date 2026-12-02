"""Recover French acts whose heading the act index missed, using their Arabic twin (26 Nov 2026, plan step D9). Free, no AI, append-only.
Why: 1,974 Arabic acts have no French work; for 468 of them the French edition of the same issue prints the act's heading. Example: the
SMIG decree 2022-187 (JO 1528): the French heading "Décret 2022-187 du 20 décembre 2022" has no "n°", so act_index.py skipped it, and the
French text of the minimum wage is in no act (chat test questions 397, 416 missed it).
Rule (the Arabic twin gives the type, number and year, so the search is narrow):
  - heading = a line of the French issue that STARTS with the type word (capitalised, as headings are; references inside sentences are
    lower-case) followed by the twin's number and year (any of n-yyyy / yyyy-n / n-yy, "n°" optional), and a title within the next 4
    lines or on the same line (portant, fixant, relatif, instituant, autorisant, modifiant, ...); "Vu" lines are never headings;
  - date = the "du <date>" of the heading line (act_index.parse_date); title = the heading's remaining words and lines up to the first
    article, "Vu", "Le Président", "DÉCRÈTE" or "ARRÊTE";
  - text = from the heading to the next capitalised act heading at a line start, a section/notice boundary (legal_graph.BOUND), an issuer
    line followed by an act word, or a second "Article premier"; at most 30 pages;
  - articles = the same article heading pattern as fix_articles_2026_11_26 (1-4 digits).
Writes (only new rows; existing rowids never change): work (twin_act_id = the Arabic act), act_text, article; the Arabic work's
twin_act_id is set to the new French act. Idempotent (an act that now exists is skipped).
Usage: python3 recover_twins.py [legal_graph.sqlite] [--dry] [--show N]
"""
import collections, os, re, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import legal_graph as LG
from act_index import heading_lines, parse_date
from fix_articles_2026_11_26 import FR4, AR4, art_no

D = LG.D
FRW = {"décret": r"D[ée]cret|DECRET|DÉCRET", "loi": r"Loi|LOI", "arrêté": r"Arr[êe]t[ée]|ARRETE|ARRÊTÉ", "ordonnance": r"Ordonnance|ORDONNANCE",
       "décision": r"D[ée]cision|DECISION|DÉCISION"}
TITLEW = re.compile(r"\b(portant|fixant|relati[fv]e?|instituant|autorisant|modifiant|abrogeant|accordant|nommant|d[ée]terminant|cr[ée]ant|"
                    r"approuvant|compl[ée]tant|d[ée]finissant|organisant|r[ée]glementant|rendant|pla[çc]ant|prorogeant|ratifiant|attribuant|"
                    r"habilitant|instaurant|[ée]tablissant|pr[ée]cisant|consacrant|d[ée]clarant|abrogeant|mettant|fixant|transf[ée]rant)\b", re.I)
STOP_TITLE = re.compile(r"^(Article|ARTICLE|Art\b|ART\b|Vu\b|VU\b|Le Pr[ée]sident|LE PR[ÉE]SIDENT|Le Premier|LE PREMIER|Sur (le )?rapport|D[ÉE]CR[ÈE]TE|ARR[ÊE]TE|Arr[êe]te\s*:|D[ée]cr[èe]te\s*:)")
NEXT_HEAD = re.compile(r"^(?:Loi|LOI|D[ée]cret|DECRET|DÉCRET|Arr[êe]t[ée]|ARRETE|ARRÊTÉ|Ordonnance|ORDONNANCE|D[ée]cision|DECISION|DÉCISION|D[ée]lib[ée]ration|Circulaire)"
                       r"\b[^\n]{0,25}?\d{1,5}\s*[-/.–]\s*\d{2,4}")
PREAMBLE = re.compile(r"^(?:L['’]Assembl[ée]e\s+[Nn]ationale|LES?\s+ASSEMBL|Le\s+S[ée]nat\s+et|Le\s+Pr[ée]sident\s+de\s+la\s+R[ée]publique\s+promulgue|"
                      r"Sur\s+(?:le\s+)?rapport|.{0,20}dont\s+la\s+teneur\s+suit)", re.I)
DATE = re.compile(r"\b(?:du|dun|din|d u|en date du)\s+(\d{1,2}\s*(?:er|°)?\s*[^\d\s]{3,}\s+\d{4}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4})", re.I)


def num_pat(n, y):
    n, y = str(int(n)), str(y)
    return rf"(?:n\s*[°º]|N\s*[°º]|n°|N°|no\.?|n o)?\s*(?:0*{n}\s*[-/.–]\s*(?:{y}|{y[2:]})|{y}\s*[-/.–]\s*0*{n})(?!\d)"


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
    pages_cache, stats, shown = {}, collections.Counter(), 0
    new_work, new_text, new_art, twin_upd = [], [], [], []
    for aid, ed, tc, n, y, d, ti, f, p, iss, ts in works:
        if ed != "ar" or tc not in FRW or not str(n).isdigit() or not str(y).isdigit() or ("fr", tc, str(n), str(y)) in have:
            continue
        ff = f.replace("-ar.pdf", ".pdf")
        if ff not in pages_cache:
            pages_cache.clear() if len(pages_cache) > 30 else None
            pages_cache[ff] = {pg: (heading_lines(t or ""), src) for pg, t, src in G.execute("select page, text, text_source from page where file=? order by page", (ff,))}
        P = pages_cache[ff]
        if not P:
            stats["french issue not held"] += 1; continue
        head = re.compile(rf"^\s*(?:{FRW[tc]})\s*{num_pat(n, y)}")
        found = None
        for pg in sorted(P):
            Lp = P[pg][0]
            for i, l in enumerate(Lp):
                if not l or not head.match(l):
                    continue
                if TITLEW.search(l) or any(TITLEW.search(x or "") for x in Lp[i + 1:i + 5]):
                    found = (pg, i); break
            if found:
                break
        if not found:
            stats["no heading line"] += 1; continue
        pg0, i0 = found
        Lp = P[pg0][0]; hl = Lp[i0]
        dm = DATE.search(hl)
        date = parse_date(re.sub(r"(\d)\s*(?:er|°)?\s*([^\d\s])", r"\1 \2", dm.group(1), count=1), "fr") if dm else None
        date_src = "fr heading" if date else ("arabic twin" if d else None)
        date = date or d
        tparts = [re.sub(rf"^\s*(?:{FRW[tc]})\s*{num_pat(n, y)}\s*", "", hl)]
        tparts[0] = DATE.sub("", tparts[0]).strip(" ,.-–")
        for x in Lp[i0 + 1:i0 + 5]:
            if not x or STOP_TITLE.match(x):
                break
            tparts.append(x.strip())
        title = re.sub(r"\s+", " ", " ".join(t for t in tparts if t)).strip(" ,.;:/")
        tm = TITLEW.search(title)
        title = title[tm.start():][:400] if tm else title[:400]
        lines, seen1, pgs = [], False, sorted(q for q in P if pg0 <= q <= pg0 + 30)
        for q in pgs:
            Lq = P[q][0]
            for j, l in enumerate(Lq[(i0 + 1) if q == pg0 else 0:]):
                if not l:
                    continue
                if NEXT_HEAD.match(l) and len(l) < 200:
                    break
                if len(l) < 140 and (LG.BOUND.match(l) or (LG._ISSUER.match(l) and any(LG.ACTWORD.match(x) for x in Lq[j + 1:j + 6] if x))):
                    break
                m = FR4.match(l)
                if m and art_no(m, "fr") == 1 and not m.group(2):
                    if seen1:
                        break
                    seen1 = True
                if seen1 and PREAMBLE.match(l):
                    break
                lines.append((q, l))
            else:
                continue
            break
        arts, cur = [], None
        for q, l in lines:
            m = FR4.match(l)
            if m:
                if cur:
                    arts.append(cur)
                cur = [None, art_no(m, "fr"), m.group(0).strip(), q, [l]]
            elif cur:
                cur[4].append(l)
        if cur:
            arts.append(cur)
        if not arts:
            stats["heading found, no article"] += 1; continue
        fid = f"fr:{tc}:{int(n)}-{y}"
        text = hl + "\n" + "\n".join(l for _, l in lines)
        if date_src == "arabic twin":
            stats["date from the Arabic twin"] += 1
        new_work.append((fid, "fr", tc, str(int(n)), str(y), date, title, ff, pg0, iss, P[pg0][1], aid))
        new_text.append((fid, pg0, lines[-1][0] if lines else pg0, len(text), text))
        new_art += [(fid, a[1], a[2], a[3], "\n".join(a[4])[:8000]) for a in arts]
        twin_upd.append((fid, aid)); stats["recovered"] += 1; stats["articles"] += len(arts)
        have.add(("fr", tc, str(int(n)), str(y)))
        if shown < show:
            shown += 1
            print(f"--- {aid} -> {fid} | {ff} p.{pg0} | date {date} ({date_src}) | {len(arts)} articles\n    heading: {hl[:120]}\n    title: {title[:160]}\n    last line: {lines[-1][1][:100] if lines else ''}")
    print(dict(stats))
    if not dry and new_work:
        c.executemany("insert into work values (?,?,?,?,?,?,?,?,?,?,?,?)", new_work)
        c.executemany("insert into act_text values (?,?,?,?,?)", new_text)
        c.executemany("insert into article values (?,?,?,?,?)", new_art)
        c.executemany("update work set twin_act_id=? where act_id=?", twin_upd)
        c.commit()
    print(f"French acts recovered: {len(new_work)}, articles appended: {len(new_art)}{' (dry run)' if dry else ''} -> {db}")


if __name__ == "__main__":
    main()
