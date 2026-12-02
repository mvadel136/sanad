"""Three article-table repairs in legal_graph.sqlite (26 Nov 2026), done IN PLACE so that no existing article rowid changes (the meaning-
search vectors are keyed by article rowid; a full rebuild of legal_graph.py would renumber them).
1. Four-digit article numbers: FR_ART / AR_ART accept 1-3 digits, so "المادة 1373" was stored as article 137 (646 articles in 9 acts:
   Commerce Code AR 2000: 373, loi 2015-032: 136, loi 2021-005: 114 FR+AR, ...). art_no and label are re-read from the article's first line.
2. Acts cut by MAX_PAGES = 80: an act longer than 80 pages lost every later article (Labour Code 2004 FR arts. 356-451, AR 419+; Insurance
   Code 1993 FR 269-378; Merchant Marine Code 1995 421-510; Commerce Code AR 1373-1466; CPP 2007 636-712; ...). The text after the cap is
   read up to the next act heading of the same issue (work.page), the first section/notice boundary (legal_graph.BOUND / issuer + act
   word) or the first restarting "Article 1"; the lines before the first new article heading continue the act's last article (its text
   is extended); new articles are APPENDED (new rowids at the end). act_text gets the extra text and the new page_end.
   Only when the continuation is sequential (its first article number = the act's last number + 1 or + 2) and the act is not a finance
   law (their annex tables restart numbering).
Idempotent: only acts whose text stops EXACTLY at the cap (page_end = page_start + MAX_PAGES) are extended; a second run changes nothing.
Usage: python3 fix_articles_2026_11_26.py [legal_graph.sqlite] [--dry]
"""
import os, re, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import legal_graph as LG
from act_index import heading_lines

D = LG.D
FR4 = re.compile(r"^(?:article|art\b)\s*[:.]?\s*[:.]?\s*(premier|1\s*er|unique(?=\s*[:.,\-–—]|\s{2,})|\d{1,4})(?!\d)\s*"
                 r"(bis|ter|quater|quinquies|sexies|septies|octies|nonies|decies|nouveau|\(nouveau\)|(?<=\d)(?:-\d{1,3}){1,3}(?![\d])|(?-i:[a-h])(?=\.))?\s*[:.\-–—)]?", re.I)
AR4 = re.compile(r"^(?:ال)?مادة\s*\(?\s*((?:" + "|".join(sorted(LG.AR_ORD, key=len, reverse=True)) + r")(?![ء-ي])|" + LG.AR_UNIQUE +
                 r"|\d{1,4}(?:\s*[-–]\s*\d{1,3})?(?!\d))\s*\)?\s*(مكرر|جديدة|\(جديدة\))?\s*[:.\-–—]?")
FINANCE = re.compile(r"finances|قانون المالية|loi de règlement|قانون التسوية", re.I)


def art_no(m, lang):
    return LG.art_no(m, lang)


def main():
    db = next((a for a in sys.argv[1:] if not a.startswith("--")), os.path.join(D, "legal_graph.sqlite"))
    dry = "--dry" in sys.argv
    c = sqlite3.connect(db)
    G = sqlite3.connect(f"file:{os.path.join(D, 'gazette.sqlite')}?mode=ro", uri=True)
    fix = []
    for rid, aid, n, tx in c.execute("select rowid, act_id, art_no, text from article"):
        first = (tx or "").translate(LG.DIGT).lstrip().split("\n", 1)[0]
        lang = "ar" if aid.startswith("ar:") else "fr"
        m = (AR4 if lang == "ar" else FR4).match(first) or (FR4 if lang == "ar" else AR4).match(first)
        if m and m.group(1).isdigit() and len(m.group(1)) == 4 and int(m.group(1)) != n:
            fix.append((int(m.group(1)), m.group(0).strip(), rid))
    print(f"1. four-digit article numbers fixed: {len(fix)}")
    if not dry:
        c.executemany("update article set art_no=?, label=? where rowid=?", fix)
    last = {f: p for f, p in G.execute("select file, max(page) from page group by file")}
    rows = c.execute("select t.act_id, t.page_start, t.page_end, w.file, w.title from act_text t join work w using(act_id) "
                     "where t.page_end - t.page_start = ?", (LG.MAX_PAGES,)).fetchall()
    added = 0
    for aid, p0, pe, f, title in rows:
        if last.get(f, 0) <= pe or FINANCE.search(title or ""):
            continue
        lang = "ar" if aid.startswith("ar:") else "fr"
        nxt = c.execute("select min(page) from work where file=? and page>?", (f, pe)).fetchone()[0]
        end = (nxt - 1) if nxt else last[f]
        lines = []
        for p, t in G.execute("select page, text from page where file=? and page between ? and ? order by page", (f, pe + 1, end)):
            Lp = heading_lines(t or "")
            stop = None
            for i, l in enumerate(Lp):
                if l and len(l) < 140 and (LG.BOUND.match(l) or (LG._ISSUER.match(l) and any(LG.ACTWORD.match(x) for x in Lp[i + 1:i + 6] if x))) \
                        and not any(LG.TOCLINE.search(x) for x in Lp[max(0, i - 2):i + 4] if x):
                    stop = i; break
            lines += [(p, l) for l in (Lp[:stop] if stop is not None else Lp)]
            if stop is not None:
                break
        last_art = c.execute("select rowid, art_no from article where act_id=? order by rowid desc limit 1", (aid,)).fetchone()
        maxno = c.execute("select max(art_no) from article where act_id=?", (aid,)).fetchone()[0] or 0
        new, lead, cur = [], [], None
        for pg, l in lines:
            m = (AR4 if lang == "ar" else FR4).match(l) or (FR4 if lang == "ar" else AR4).match(l)
            if m:
                n = art_no(m, "ar" if m.re is AR4 else "fr")
                if n == 1 and not m.group(2):
                    break
                if cur and n is not None and cur[1] is not None and n < cur[1] - 20:
                    break
                if cur:
                    new.append(cur)
                cur = [aid, n, m.group(0).strip(), pg, [l]]
            elif cur:
                cur[4].append(l)
            else:
                lead.append(l)
        if cur:
            new.append(cur)
        if not new or not (maxno < new[0][1] <= maxno + 2):
            print(f"   skip {aid}: continuation not sequential (last {maxno}, next {new[0][1] if new else None})")
            continue
        used = [l for _, l in lines[:len(lead) + sum(len(x[4]) for x in new)]]
        lead = lead[:200]
        last_page = max(x[3] for x in new)
        print(f"2. {aid}: +{len(new)} articles ({new[0][1]}-{new[-1][1]}), pages {pe + 1}-{last_page}" + (f", {len(lead)} lines continue art. {last_art[1]}" if lead else ""))
        added += len(new)
        if dry:
            continue
        if lead and last_art:
            c.execute("update article set text = text || ? where rowid=?", ("\n" + "\n".join(lead), last_art[0]))
        c.executemany("insert into article values (?,?,?,?,?)", [tuple(x[:4]) + ("\n".join(x[4])[:8000],) for x in new])
        c.execute("update act_text set text = text || ?, page_end=?, n_chars = n_chars + ? where act_id=?",
                  ("\n" + "\n".join(used), last_page, 1 + len("\n".join(used)), aid))
    TASH = re.compile("[\u064B-\u0652\u0640]")
    split_rows, upd_text = [], []
    for rid, aid, n, lab, pg, tx in c.execute("select rowid, act_id, art_no, label, page, text from article where act_id like 'ar:%'").fetchall():
        if not tx or not TASH.search(tx):
            continue
        L = tx.split("\n"); keep, cur, new = [], None, []
        for i, l in enumerate(L):
            m = AR4.match(TASH.sub("", l).translate(LG.DIGT)) if i > 0 else None
            if m and art_no(m, "ar") is not None:
                if cur:
                    new.append(cur)
                cur = [aid, art_no(m, "ar"), m.group(0).strip(), pg, [l]]
            elif cur:
                cur[4].append(l)
            else:
                keep.append(l)
        if cur:
            new.append(cur)
        if new:
            upd_text.append(("\n".join(keep), rid)); split_rows += [tuple(x[:4]) + ("\n".join(x[4])[:8000],) for x in new]
    print(f"3. Arabic articles split at headings hidden by diacritics: {len(upd_text)} articles, {len(split_rows)} articles appended")
    if not dry:
        c.executemany("update article set text=? where rowid=?", upd_text)
        c.executemany("insert into article values (?,?,?,?,?)", split_rows)
        c.commit()
    print(f"articles appended: {added + len(split_rows)}{' (dry run)' if dry else ''} -> {db}")


if __name__ == "__main__":
    main()
