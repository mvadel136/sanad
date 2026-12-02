"""Legal data model of the Journal officiel (plan task 4a), after Akoma Ntoso / ELI / Légifrance LEGI:
  work          = act (from acts.sqlite act table; key edition:type:number-year — FR and AR are two EXPRESSIONS of one work,
                  linked by the twin table)
  act_text      = the act's full text, from its heading to the next act heading in the same issue (max 8 pages)
  article       = "Article N / المادة N" units of that text (label, number, text, page)
  event         = publication + amend / complete / repeal events (from titles now; from article-level extraction in task 4b)
  status_at()   = presumed_in_force / amended / repealed / unknown on a date, WITH evidence. Rules (RESEARCH-LEGAL-RAG §1):
                  express repeal ends the work; no known repeal = "presumed in force" (never "in force"); a repeal never revives.
Output: 08-journal-officiel-texte/legal_graph.sqlite
Usage: ~/venvs/general/bin/python -I legal_graph.py [--sample 10]
"""
import argparse, collections, json, os, random, re, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from act_index import heading_lines
from act_index import REF, REF_CLASS, split_num, parse_date as _pdate
from act_index import norm_ar

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
AR_ORD = {"الأولى": 1, "الاولى": 1, "الأول": 1, "الثانية": 2, "الثالثة": 3, "الرابعة": 4, "الخامسة": 5, "السادسة": 6, "السابعة": 7,
          "الثامنة": 8, "التاسعة": 9, "العاشرة": 10, "الحادية عشرة": 11, "الثانية عشرة": 12, "الثالثة عشرة": 13, "الرابعة عشرة": 14,
          "الخامسة عشرة": 15, "الأخيرة": 999}
_U = ["", "الحادية", "الثانية", "الثالثة", "الرابعة", "الخامسة", "السادسة", "السابعة", "الثامنة", "التاسعة"]
_T = {"العشرون": 20, "الثلاثون": 30, "الأربعون": 40, "الاربعون": 40, "الخمسون": 50}
AR_ORD.update({"الاولي": 1, "الأولي": 1, **_T})
for _i in range(1, 10):
    AR_ORD.setdefault(f"{_U[_i]} عشرة", 10 + _i); AR_ORD.setdefault(f"{_U[_i]} عشر", 10 + _i)
    for _t, _v in _T.items():
        AR_ORD[f"{_U[_i]} و{_t}"] = AR_ORD[f"{_U[_i]} و {_t}"] = _v + _i
AR_UNIQUE = r"(?:ال)?(?:وحيدة|فريدة)(?=\s*[:.,\-–—]|\s{2,})"
from act_index import ISSUER as _ISSUER
from act_index import NF_HEAD as _NF_HEAD, NF_CUT as _NF_CUT, SIGN as _SIGN
_SIGNATORY_STOP = re.compile(r"CONVENTION|ANNEXE|ACCORD|TITRE|CHAPITRE|EXPOS|STATUTS?\b|PROTOCOLE|CAHIER|ARTICLE|ART\.|TABLEAU|LISTE|R[ÈE]GLEMENT", re.I)


_ANNEXED = re.compile(r"\bannex[ée]e?s?\b|ci-annex|en\s+annexe|ci-joint|joint[e]?s?\s+(?:à|a)\s+la\s+pr[ée]sente|الملحق|ملحق", re.I)
_DIRECT_FR = re.compile(r"^(?:(?:Art(?:icle)?\.?|ART\.?)\s*\d+\s*(?:er)?\s*[.:—–-]*\s*)?(?:Sont|Est|Se\s+trouvent?)\s+(?:et\s+demeurent\s+)?abrog[ée]e?s?\s*:?\s*"
                        r"(?:la|le|les|l['’])\s*(?:loi|d[ée]cret|ordonnance|arr[êe]t[ée]|d[ée]lib[ée]ration)s?\s*(?:organique\s+)?(?:n\s*[°º]|no)\.?\s*(?P<n>[\d][\d .\-/]*)", re.I)
_DIRECT_AR = re.compile(r"^(?:(?:ال)?مادة\s+\S+\s*[:.\-–]*\s*)?(?:يلغى|تلغى|ألغي|يلغي\s+هذا\s+(?:القانون|المرسوم|الأمر\s+القانوني))\s+"
                        r"(?:ال)?(?:قانون|مرسوم|أمر\s+قانوني|مقرر)\s+(?:رقم\s*)?(?P<n>[\d][\d .\-/]*)")


def direct_repeal(quote, target_number, target_year):
    """HFIX8: True when the repeal clause names the target act itself (its number and year) as the first object of the repeal verb."""
    q = re.sub(r"\s+", " ", quote or "").strip().translate(DIGT)
    m = _DIRECT_FR.match(q) or _DIRECT_AR.match(q)
    if not m or not target_number or not target_year:
        return False
    nums = [x for x in re.split(r"\D+", m.group("n")) if x]
    return str(target_number) in [x.lstrip("0") or "0" for x in nums] and (str(target_year)[2:] in nums or str(target_year) in nums)


def _sig_block_end(lines, li):
    """HFIX: index of the first line after a signature block ("Fait à Nouakchott, le …" then the signatories' short lines: names, "Le
    Ministre de …"); stops at a long line, a title word (CONVENTION, ANNEXE, TITRE, ARTICLE …) or 10 lines on."""
    j = li + 1
    while j < len(lines) and j <= li + 10:
        x = lines[j][1].strip()
        if x and (len(x) > 60 or _SIGNATORY_STOP.search(x)):
            break
        j += 1
    return j
from live_view import live_articles
BOUND = re.compile(
    r"^(?:[IVX]{1,4}\s*[-–.)]\s*)?(?:LOIS|ORDONNANCES|D[EÉ]CRETS|ARR[EÊ]T[EÉ]S|D[EÉ]CISIONS|CIRCULAIRES|ACTES\s+DIVERS|AVIS|ANNONCES|Actes\s+divers)(?:\s*(?:ET|&|,|et)\s*(?:LOIS|ORDONNANCES|D[EÉ]CRETS|ARR[EÊ]T[EÉ]S|D[EÉ]CISIONS|CIRCULAIRES|ACTES\s+DIVERS|AVIS|ANNONCES|Actes\s+divers))*\s*[:.]?\s*$"
    r"|^(?:AVIS|ANNONCE|R[EÉ]C[EÉ]PISS[EÉ]|R[ée]c[ée]piss[ée])\s*(?:N[°o]|n[°o]|de\s+d[ée]claration|d.appel|de\s+vacance|au\s+public|de\s+perte)"
    r"|^(?:إشعار|اشعار)\s+(?:بطلب|بإيداع|بايداع)|^(?:إعلانات|اعلانات)\s*[:.]?\s*$|^(?:وصل)\s+(?:رقم|إيداع|ايداع|تصريح)")
TOCLINE = re.compile(r"\.{4,}|…{2,}|\.\s?\.\s?\.\s?\.")
ACTWORD = re.compile(r"^(?:d[ée]cret|arr[êe]t[ée]|d[ée]cision|loi\b|ordonnance|circulaire|d[ée]lib[ée]ration|مرسوم|مقرر|قرار|قانون|أمر|امر)", re.I)
FR_ART = re.compile(r"^(?:article|art\b)\s*[:.]?\s*[:.]?\s*(premier|1\s*er|unique(?=\s*[:.,\-–—]|\s{2,})|\d{1,3})\s*"
                    r"(bis|ter|quater|quinquies|sexies|septies|octies|nonies|decies|nouveau|\(nouveau\)|(?<=\d)(?:-\d{1,3}){1,3}(?![\d])|(?-i:[a-h])(?=\.))?\s*[:.\-–—)]?", re.I)
AR_ART = re.compile(r"^(?:ال)?مادة\s*\(?\s*((?:" + "|".join(sorted(AR_ORD, key=len, reverse=True)) + r")(?![ء-ي])|" + AR_UNIQUE +
                    r"|\d{1,4}(?:\s*[-–]\s*\d{1,3})?(?!\d))\s*\)?\s*(مكرر|جديدة|\(جديدة\))?\s*[:.\-–—]?")
REPLACE = re.compile(r"abrog\w*\s+et\s+rempla\w*|يلغي\s+و\s*يحل\s+محل|يلغى\s+و\s*يحل\s+محل|تلغى\s+و\s*تحل\s+محل|يلغي\s+و\s*يعوض|ألغى\s+و\s*حل\s+محل", re.I)
MAX_PAGES = 80
DIGT = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def art_no(m, lang):
    x = m.group(1).replace(" ", "").lower()
    if lang == "fr":
        return 1 if x in ("premier", "1er", "unique") else int(x)
    if re.fullmatch(r"(?:ال)?(?:وحيدة|فريدة)", m.group(1)):
        return 1
    if re.fullmatch(r"\d+[-–]\d+", x):
        return max(int(p) for p in re.split(r"[-–]", x))
    return AR_ORD.get(m.group(1), None) or (int(x) if x.isdigit() else None)


def compound(m):
    """DF2 F2: an Arabic "a-b" article number (never a restart of the numbering)."""
    return bool(re.search(r"\d\s*[-–]\s*\d", m.group(1)))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--sample", type=int, default=0); a = ap.parse_args()
    A = sqlite3.connect(f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro", uri=True)
    G = sqlite3.connect(f"file:{os.path.join(D, 'gazette.sqlite')}?mode=ro", uri=True)
    heads = collections.defaultdict(list)
    for f, p, ln in A.execute("select file, page, line from occurrence where in_contents=0 and line is not null"):
        heads[f].append((p, ln))
    for f in heads:
        heads[f].sort()
    acts = A.execute("select act_id, edition, type_class, number, number_year, date, title, file, page, line, issue, text_source from act "
                     "where line is not null").fetchall()
    by_file = collections.defaultdict(list)
    for x in acts:
        by_file[x[7]].append(x)
    out_db = os.environ.get("SANAD_LG_OUT") or os.path.join(D, "legal_graph.sqlite")
    if os.path.exists(out_db):
        os.replace(out_db, out_db + ".prev")
    c = sqlite3.connect(out_db)
    c.executescript("""
create table work(act_id primary key, edition, type_class, number, number_year, date, title, file, page, issue, text_source, twin_act_id);
create table act_text(act_id primary key, page_start int, page_end int, n_chars int, text);
create table article(act_id, art_no int, label, page int, text);
create table event(kind, act_id, target_class, target_number, target_year, target_article, date, source, confidence, method, target_date);
create index art_a on article(act_id, art_no); create index ev_t on event(target_class, target_number, target_year); create index work_key on work(type_class, number, number_year, edition); create index work_file on work(file);
""")
    create_alias_view(c)
    twin = {}
    for fr, ar in A.execute("select act_id_fr, act_id_ar from twin"):
        twin[fr] = ar; twin[ar] = fr
    c.executemany("insert into work values (?,?,?,?,?,?,?,?,?,?,?,?)", [x[:9] + (x[10], x[11], twin.get(x[0])) for x in acts])
    n_art = collections.Counter(); stats = collections.Counter()
    for f, L in by_file.items():
        pages = {p: heading_lines(t or "") for p, t in G.execute("select page, text from page where file=?", (f,))}
        toc = lambda Lp, i: any(TOCLINE.search(x) for x in Lp[max(0, i - 2):i + 4] if x)
        bounds = sorted(set(heads[f]) | {(p, i) for p, Lp in pages.items() for i, l in enumerate(Lp) if l and len(l) < 140 and (
            BOUND.match(l) or (_ISSUER.match(l) and any(ACTWORD.match(x) for x in Lp[i + 1:i + 6] if x))) and not toc(Lp, i)})
        lang = "ar" if f.endswith("-ar.pdf") else "fr"
        for x in L:
            aid, p0, l0 = x[0], x[8], x[9]
            nxt = next(((p, ln) for p, ln in bounds if (p, ln) > (p0, l0)), None)
            lines, p = [], p0
            while p in pages and p <= p0 + MAX_PAGES:
                Lp = pages[p]; s = l0 if p == p0 else 0
                e = nxt[1] if nxt and nxt[0] == p else len(Lp)
                lines += [(p, l) for l in Lp[s:e]]
                if nxt and nxt[0] == p:
                    break
                p += 1
            text = "\n".join(l for _, l in lines)
            c.execute("insert into act_text values (?,?,?,?,?)", (aid, p0, lines[-1][0] if lines else p0, len(text), text))
            cur = None; seen_first = False; cut_i = None
            nf_act = bool(lines) and bool(_NF_HEAD.match(lines[0][1] or "") or _NF_CUT.match(lines[0][1] or ""))
            sig_end, max_n, cur_li = None, 0, 0
            for li, (pg, l) in enumerate(lines):
                if nf_act and sig_end is None and max_n and _SIGN.match(l):
                    sig_end = _sig_block_end(lines, li)
                la = norm_ar(l)
                m = AR_ART.match(la) if lang == "ar" else FR_ART.match(l)
                m = m or (FR_ART.match(l) if lang == "ar" else AR_ART.match(la))
                if m:
                    n = art_no(m, "ar" if m.re is AR_ART else "fr")
                    quoted = bool(m.group(2)) or (m.re is AR_ART and compound(m))
                    uniq = bool(re.fullmatch(r"unique|(?:ال)?(?:وحيدة|فريدة)", m.group(1).strip().lower()))
                    if nf_act and sig_end is not None and li >= sig_end and not quoted and n <= max_n and \
                            _ANNEXED.search("\n".join(x for _, x in lines[:sig_end])):
                        nf_act = False; stats["number-first act kept with its annex"] += 1
                    if nf_act and sig_end is not None and li >= sig_end and not quoted and n <= max_n:
                        stats["cut_at_signature (number-first)"] += 1; cut_i = sig_end
                        if cur:
                            cur[4] = cur[4][:max(1, sig_end - cur_li)]
                        break
                    if n == 1 and not quoted and not uniq and seen_first:
                        stats["cut_at_restart"] += 1; cut_i = li
                        break
                    seen_first = seen_first or (n == 1 and not uniq)
                    if cur:
                        c.execute("insert into article values (?,?,?,?,?)", tuple(cur[:4]) + ("\n".join(cur[4]),))
                    cur = [aid, n, m.group(0).strip(), pg, [l]]; cur_li = li
                    if not quoted:
                        max_n = max(max_n, n)
                elif cur:
                    cur[4].append(l)
            if cur:
                c.execute("insert into article values (?,?,?,?,?)", tuple(cur[:4]) + ("\n".join(cur[4]),))
            if cut_i:
                t2 = "\n".join(l for _, l in lines[:cut_i])
                c.execute("update act_text set text=?, n_chars=?, page_end=? where act_id=?", (t2, len(t2), lines[cut_i - 1][0] if cut_i else p0, aid))
                stats["act_text_cut"] += 1
            k = c.execute("select count(*) from article where act_id=?", (aid,)).fetchone()[0]
            n_art[aid] = k; stats["acts"] += 1; stats["with_articles"] += k > 0
    c.executemany("insert into event values (?,?,?,?,?,?,?,?,?,?,?)",
                  [("publication", aid, None, None, None, None, date, f"{f} p.{p}", 1.0, "act_index heading", None)
                   for aid, date, f, p in A.execute("select act_id, date, file, page from act")])
    PART = re.compile(r"certaines dispositions|certains articles|l.article|des articles|بعض ترتيبات|بعض أحكام|بعض مواد|المادة|المواد|contrair|المخالفة", re.I)
    titles = {k: t or "" for k, t in A.execute("select act_id, title from act")}
    part_kind = lambda k, aid: ("amends" if k == "repeals" and PART.search(titles.get(aid, "")) else k)
    has_td = "target_date" in [x[1] for x in A.execute("pragma table_info(relation)")]
    c.executemany("insert into event values (?,?,?,?,?,?,?,?,?,?,?)",
                  [(part_kind(k, aid), aid, tc, tn, ty, None, d, f"{f} p.{p}", 0.9, "title wording (act_index relation)", td)
                   for aid, k, tc, tn, ty, d, f, p, td in A.execute(
                       "select r.act_id, r.kind, r.target_class, r.target_number, r.target_year, a.date, a.file, a.page, "
                       + ("r.target_date " if has_td else "null ") + "from relation r join act a on a.act_id=r.act_id")])
    log = os.path.join(HERE, "amend-extract.jsonl")
    if os.path.exists(log):
        k = 0
        for line in open(log):
            x = json.loads(line); pub = c.execute("select date from work where act_id=?", (x["act_id"],)).fetchone()
            for op in x["ops"]:
                if not isinstance(op, dict) or "confidence" not in op:
                    continue
                kind = {"repeal": "repeals", "modify": "amends", "replace": "amends", "insert": "completes", "complete": "completes"}.get(op.get("operation"), "amends")
                qn = re.sub(r"[-‐]\s*\n\s*", "", op.get("quote") or "").translate(DIGT)
                if kind == "repeals" and re.search(r"en ce qui concerne|pour ce qui concerne|dispositions relatives|en tant qu.|المتعلقة ب|المتعلق ب|فيما يخص|فيما يتعلق|في ما يتعلق", qn, re.I):
                    kind = "repeals_contrary"
                elif kind == "repeals" and re.search(r"contrair|المخالفة|المنافية|المخالف", qn, re.I) and \
                        not direct_repeal(qn, op.get("target_number_n"), op.get("target_year")):
                    kind = "repeals_contrary"
                elif kind == "repeals" and not re.search(r"abrog|rapport[ée]|annul|يلغ|تلغ|ألغ|يُلغ|إلغاء", qn, re.I) \
                        and not repeal_verb_before(c, x["act_id"], qn):
                    kind = "amends"
                elif kind == "repeals" and not (op.get("target_number_n") and re.search(rf"(?<!\d)0*{re.escape(str(op.get('target_number_n')))}(?!\d)", qn)):
                    kind = "repeals_unverified"
                if kind in ("amends", "completes") and not op.get("article"):
                    mr = REPLACE.search(qn)
                    if mr and not re.match(r"\s*(?:certaines|quelques|les\s+dispositions\s+de\s+l|l[’']article|les\s+articles|بعض|المادة|المواد|ترتيبات\s+المادة|أحكام\s+المادة)", qn[mr.end():mr.end() + 40], re.I) \
                            and op.get("target_number_n") and re.search(rf"(?<!\d)0*{re.escape(str(op.get('target_number_n')))}(?!\d)", qn[mr.end():]):
                        kind = "repeals"
                eff = op.get("effective") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(op.get("effective"))) else (pub[0] if pub else None)
                td = op.get("target_date") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(op.get("target_date"))) else None
                c.execute("insert into event values (?,?,?,?,?,?,?,?,?,?,?)", (kind, x["act_id"], op.get("target_class"), op.get("target_number_n"),
                          op.get("target_year"), str(op["article"]) if op.get("article") else None, eff,
                          json.dumps({"quote": op.get("quote")}, ensure_ascii=False)[:600], op["confidence"], "sonnet-article", td)); k += 1
        print("re-imported", k, "article-level events from", log)
    print("amendments stated in later texts:", mine_mentions(c))
    sc = os.path.join(HERE, "subject-check.jsonl")
    c.execute("create table subject_check(act_id, target_class, target_number, target_year, target_date, verdict, gap_days int, model)")
    if os.path.exists(sc):
        c.executemany("insert into subject_check values (?,?,?,?,?,?,?,?)", [tuple(d.get(k) for k in ("act_id", "target_class", "target_number", "target_year",
                      "target_date", "verdict", "gap_days", "model")) for d in map(json.loads, open(sc))])
    c.commit()
    import subprocess
    subprocess.run([sys.executable, "-I", os.path.join(HERE, "issue_dates.py")], check=True)
    print(f"acts: {stats['acts']}; with >= 1 article: {stats['with_articles']} ({stats['with_articles'] / max(1, stats['acts']):.0%}); "
          f"articles: {sum(n_art.values())}; events: {c.execute('select count(*) from event').fetchone()[0]}")
    if a.sample:
        random.seed(3)
        for aid in random.sample([k for k, v in n_art.items() if v], a.sample):
            arts = c.execute("select art_no, label, substr(text,1,90) from article where act_id=? order by rowid", (aid,)).fetchall()
            print(aid, "|", [(r[0], r[1]) for r in arts][:8], "|", arts[0][2].replace("\n", " "))


MENTION_FR = re.compile(r"(modifi[ée]e?s?(?:\s*,?\s*et\s+compl[ée]t[ée]e?s?)?|compl[ée]t[ée]e?s?)\s+par\s+", re.I)
MENTION_AR = re.compile(r"(?:المعدل|المعدلة|المعدّل|المعدّلة)(?:\s+و\s*(?:المكمل|المكملة|المتمم|المتممة))?\s+(?:ب|بموجب\s+)")
TYPEW = re.compile(r"(?:les?\s+|la\s+|l[’']\s*)?(lois?|ordonnances?|d[ée]crets?|arr[êe]t[ée]s?)\s*(?:organiques?\s*)?(?:n\s*[°º]?|n°|no)?\s*", re.I)
TYPEW_AR = re.compile(r"(?:ال)?(القانون|قانون|الأمر القانوني|أمر قانوني|المرسوم|مرسوم|المقرر|مقرر)\s*(?:رقم)?\s*")
NUMTOK = re.compile(r"(?<![\d])(\d{1,4}\s*[-–/.]\s*\d{2,4})(?![\d])")


def _key(tc, raw):
    n, y, _ = split_num(raw, None)
    parts = [x for x in re.split(r"\s*[-–/.]\s*", raw.strip()) if x]
    if y is None and len(parts) == 2 and all(x.isdigit() for x in parts):
        a_, b_ = parts
        if len(a_) == 2 and len(b_) >= 2:
            y, n = ("19" if int(a_) > 40 else "20") + a_, b_.lstrip("0") or "0"
        elif len(b_) == 2:
            y, n = ("19" if int(b_) > 40 else "20") + b_, a_.lstrip("0") or "0"
    return (tc, n, y) if y else None


def mine_mentions(c):
    """Amendments STATED in later texts: "la loi n° 60.135 du 25 juillet 1960, modifiée par les lois n° 62.044 …", "المرسوم رقم X
    المعدل بالمرسوم رقم Y". Each gives an 'amends' event (method 'mention', confidence 0.8) dated by the AMENDING act's own date, and
    only when that act is in the index, is not the target itself, and is dated after the target. Repeals are NOT taken from this source."""
    works = collections.defaultdict(list)
    for aid, tc, n, y, d in c.execute("select act_id, type_class, number, number_year, date from work where number_year is not null"):
        works[(tc, str(n), str(y))].append((aid, d))
    seen, rows = set(), []
    for src_aid, text in c.execute("select act_id, text from act_text").fetchall():
        t = re.sub(r"-\n(?=\S)", "", text).replace("\n", " ").translate(DIGT)
        for m in REF.finditer(t):
            tgt = _key(REF_CLASS.get(m.group(1).lower(), m.group(1).lower()), m.group(2))
            if not tgt or tgt not in works:
                continue
            tail = t[m.end():m.end() + 220]
            dm = re.match(r"\s*(?:du|en date du|الصادر بتاريخ|الصادر في|المؤرخ في|بتاريخ)\s*([^,;،]{6,30})", tail)
            tdate = None
            if dm:
                try:
                    tdate = _pdate(dm.group(1), "ar" if re.search(r"[\u0600-\u06FF]", dm.group(1)) else "fr")
                except Exception:
                    tdate = None
            mm = MENTION_FR.search(tail[:120]) or MENTION_AR.search(tail[:120])
            if not mm:
                continue
            between = tail[:mm.start()]
            if re.search(r"[;.]\s|portant|relati|fixant|المتعلق|المتضمن|المحدد|القاضي", between[(dm.end() if dm else 0):]) and len(between) > 60:
                continue
            after = tail[mm.end():mm.end() + 160]
            tw = TYPEW.match(after) or TYPEW_AR.match(after)
            tc2 = None
            if tw:
                w = tw.group(1).lower().rstrip("s")
                tc2 = {"loi": "loi", "ordonnance": "ordonnance", "décret": "décret", "decret": "décret", "arrêté": "arrêté", "arrete": "arrêté",
                       "القانون": "loi", "قانون": "loi", "الأمر القانوني": "ordonnance", "أمر قانوني": "ordonnance", "المرسوم": "décret", "مرسوم": "décret",
                       "المقرر": "arrêté", "مقرر": "arrêté"}.get(w)
            if not tc2:
                continue
            span = re.split(r"[;)]|\s(?:portant|relati|fixant|sur\s+l|المتعلق|المتضمن|المحدد|القاضي)\b", after[tw.end():])[0][:110]
            for nm in NUMTOK.finditer(span):
                am = _key(tc2, nm.group(1))
                if not am or am == tgt or am not in works:
                    continue
                cands = [x for x in works[am] if "@" not in x[0]] or works[am]
                if len({d for _, d in cands}) != 1:
                    continue
                am_aid, am_date = cands[0]
                near = {d for _, d in works[tgt] if d and tdate and _day(d) is not None and _day(tdate) is not None and abs(_day(d) - _day(tdate)) <= 3}
                tg_dates = near or {d for a_, d in works[tgt] if d and "@" not in a_} or {d for _, d in works[tgt] if d}
                if not am_date or any(am_date <= d for d in tg_dates if d):
                    continue
                k = (am_aid, tgt)
                if k in seen:
                    continue
                seen.add(k)
                quote = t[max(0, m.start() - 10):m.end() + mm.end() + nm.end() + tw.end() + 5][:300]
                rows.append(("amends", am_aid, tgt[0], tgt[1], tgt[2], None, am_date,
                             json.dumps({"quote": quote, "stated_in": src_aid}, ensure_ascii=False)[:600], 0.8, "mention", tdate))
    c.executemany("insert into event values (?,?,?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


_ATXT = {}


def repeal_verb_before(c, aid, quote):
    """True if the quote sits in the acting act's text within 600 characters AFTER a repeal verb, with no "supprim" in between."""
    if aid not in _ATXT:
        r = c.execute("select text from act_text where act_id=?", (aid,)).fetchone()
        _ATXT[aid] = re.sub(r"\s+", " ", (r[0] if r else "").translate(DIGT))
    if re.search(r"supprim|حذف|يحذف", quote, re.I):
        return False
    t = _ATXT[aid]; q = re.sub(r"\s+", " ", quote).strip()[:40]
    i = t.find(q) if len(q) >= 15 else -1
    if i < 0:
        return False
    w = t[max(0, i - 600):i]
    m = list(re.finditer(r"abrog|rapport[ée]|annul|يلغ|تلغ|ألغ|يُلغ|إلغاء", w, re.I))
    return bool(m) and not re.search(r"supprim|حذف", w[m[-1].start():], re.I)


_STOPW = {"portant", "relatif", "relative", "fixant", "decret", "arrete", "يتضمن", "يقضي", "المتعلق", "المرسوم", "بتاريخ", "الصادر"}


def one_char_date(a, b):
    """DF2 R10 (30 Nov 2026; french-numbers-money.md §5b, proposed KNOWN-TRAPS T12): two ISO dates that differ by exactly one character."""
    return bool(a and b) and len(a) == len(b) == 10 and sum(x != y for x, y in zip(a, b)) == 1


def title_overlap(source, title):
    """DF2 R10: share of the act title's content words (>= 4 letters, accents and harakat folded) found in the event's quote."""
    import unicodedata
    try:
        q = json.loads(source).get("quote") or "" if source and source.lstrip().startswith("{") else (source or "")
    except ValueError:
        q = source or ""
    def ws(s):
        s = unicodedata.normalize("NFKD", (s or "").lower()); s = "".join(c for c in s if unicodedata.category(c) != "Mn")
        return {w for w in re.findall(r"[a-z\u0621-\u064a]{4,}", s) if w not in _STOPW}
    t = ws(title)
    return len(t & ws(q)) / len(t) if t else 0.0


ALIAS_SQL = "case when instr(act_id, '@') > 0 then substr(act_id, 1, instr(act_id, '@') - 1) else act_id end"


def create_alias_view(c):
    c.execute(f"create index if not exists work_alias on work({ALIAS_SQL})")
    c.execute(f"create view if not exists act_alias as select {ALIAS_SQL} as alias, act_id from work")


def plain_id(act_id):
    return (act_id or "").split("@", 1)[0]


def _day(s):
    from act_index import day_no
    try:
        return day_no(s)
    except (TypeError, ValueError, AttributeError):
        return None


def event_owner(siblings, target_date):
    """SPLIT: the act of one (type, number, year) that an event's target date designates: the act dated nearest to it, within 3 days;
    None if no act is that close or two are equally close."""
    t = _day(target_date)
    if t is None:
        return None
    gaps = sorted((abs(_day(d) - t), a) for a, d, *_ in siblings if d and _day(d) is not None)
    if not gaps or gaps[0][0] > 3 or (len(gaps) > 1 and gaps[1][0] == gaps[0][0]):
        return None
    return gaps[0][1]


def split_rule(sib, act_id, target_date):
    """SPLIT: does an event naming this act's (type, number, year) apply to act_id? sib = the acts of that key in act_id's edition.
    True / False = decided by the split rule; None = no decision (one act only, or no act within 3 days: the caller's usual date rule).
    - no target date: the plain id only (as before the split); never a "<plain id>@<date>" act (ambiguous citation);
    - a target date: the act dated nearest to it within 3 days; if two acts share that distance (same day), the plain id when it is one
      of them, never a split act."""
    if len(sib) < 2:
        return None
    split = "@" in act_id
    if not target_date:
        return not split
    own = event_owner(sib, target_date)
    if own is not None:
        return own == act_id
    t = _day(target_date)
    near = [a for a, d, *_ in sib if d and t is not None and _day(d) is not None and abs(_day(d) - t) <= 3]
    if near:
        return (not split) and act_id in near
    return None


UNKNOWN = "split: target act unknown"


def split_decide(sib, act_id, target_date, method="", twin=None, twin_sib=()):
    """split3: does an event naming this act's key apply to act_id? Same answers as split_rule, plus (review defects 1 and 2):
    - an event marked UNKNOWN applies to no act (False);
    - an event whose target date designates, in the OTHER edition, this act's own twin applies here too, whatever this act's own date
      (ar:décret:23-2002 is dated 25 Apr in its edition, its French twin 15 Apr: the repeal "du 15 avril 2002" is theirs), unless the date
      designates another act of this act's own edition.
    sib / twin_sib: (act_id, date[, title]) of the key in this act's edition / in the twin's edition."""
    if UNKNOWN in (method or ""):
        return False
    if target_date and twin and twin_sib and not (len(sib) > 1 and event_owner(sib, target_date) is not None):
        t = _day(target_date)
        if len(twin_sib) > 1:
            tw = event_owner(twin_sib, target_date)
        else:
            d0 = _day(twin_sib[0][1]) if twin_sib[0][1] else None
            tw = twin_sib[0][0] if d0 is not None and t is not None and abs(d0 - t) <= 3 else None
        if tw == twin:
            return True
    return split_rule(sib, act_id, target_date)


def r10_claim(sib, target_date, source):
    """SPLIT + DF2 R10: exactly one other act of the key has a date one character away from the target date AND matches the event's subject
    clearly better than the nearest-dated act (title overlap >= 0.3 and >= the nearest act's + 0.2): a misprinted or misread date of THAT act (décret
    2013-019 "du 18/02/2013" = the act stored with 2012-02-18, not the decree of 17 Feb 2013 on the same number). sib rows: (id, date, title)."""
    if len(sib) < 2 or not target_date:
        return None
    own = event_owner(sib, target_date)
    if own is None:
        return None
    tt = {a: t for a, d, t in sib}
    ow = title_overlap(source, tt.get(own))
    cl = [a for a, d, t in sib if a != own and one_char_date(target_date, d) and title_overlap(source, t) >= max(0.3, ow + 0.2)]
    return cl[0] if len(cl) == 1 else None


def _key_events(con, tc, num, yr):
    """The change events naming a (type, number, year), as status_at reads them: (kind, acting act [+ uncertainty note], date, source,
    target_date, subject-check verdict, target_article, method, acting act id)."""
    has_sc = con.execute("select 1 from sqlite_master where name='subject_check'").fetchone()
    return con.execute("select e.kind, case when e.method like '%acting act uncertain%' then e.act_id || ' [' || substr(e.method, instr(e.method, 'acting act uncertain')) || ']' else e.act_id end, e.date, e.source, e.target_date" + (", sc.verdict, e.target_article, e.method, e.act_id from event e left join subject_check sc on sc.act_id=e.act_id and sc.target_class=e.target_class and sc.target_number=e.target_number and sc.target_year=e.target_year and sc.target_date is e.target_date " if has_sc else ", null, e.target_article, e.method, e.act_id from event e ") +
                       "where e.target_class=? and e.target_number=? and e.target_year=? "
                       "and e.kind in ('repeals','repeals_contrary','amends','completes') order by e.date", (tc, num, yr)).fetchall()


def _event_rule(con, act_id, tc, num, yr, pub, title):
    """(far, ambiguous, sib): far(e) is True when an event row of _key_events does NOT apply to act_id (another act of the number, a
    target date more than 3 days away, ...); ambiguous collects the events reported on a split act without being applied to it."""
    from datetime import date as _d
    sib = con.execute("select act_id, date, title from work where type_class=? and number=? and number_year=? and edition=(select edition "
                      "from work where act_id=?)", (tc, num, yr, act_id)).fetchall()
    split = "@" in act_id
    ambiguous = []
    tw = con.execute("select twin_act_id from work where act_id=?", (act_id,)).fetchone()
    tw = tw[0] if tw else None
    tw_sib = con.execute("select act_id, date from work where type_class=? and number=? and number_year=? and edition=(select edition from work "
                         "where act_id=?)", (tc, num, yr, tw)).fetchall() if tw else []
    tw_sib = tw_sib if any(a == tw for a, _ in tw_sib) else []

    def far(e):
        if UNKNOWN in (e[7] or ""):
            if e not in ambiguous:
                ambiguous.append(e)
            return True
        cl = r10_claim(sib, e[4], e[3])
        if cl is not None:
            return cl != act_id
        r = split_decide(sib, act_id, e[4], e[7], tw, tw_sib)
        if r is not None:
            if not r and split and (not e[4] or event_owner(sib, e[4]) is None) and e not in ambiguous:
                ambiguous.append(e)
            return not r
        try:
            gap = abs((_d.fromisoformat(e[4]) - _d.fromisoformat(pub)).days) if e[4] and pub else 0
        except ValueError:
            gap = 0
        if gap > 3 and e[5] != "SAME" and one_char_date(e[4], pub) and title_overlap(e[3], title) >= 0.3:
            return False
        if split and e[5] == "SAME":
            return True
        return gap > 3 and e[5] != "SAME"
    return far, ambiguous, sib


def event_applies_to(con, act_id, by_act_id):
    """Split3 (verification of 1 Dec): True if at least one change event of the act by_act_id that names act_id's (type, number, year)
    is applied to act_id by the status engine (same rule as status_at, any date). Readers that state a change in words (the agent's
    title-based STATUT lines) use it, so they never say what the status engine does not apply."""
    w = con.execute("select type_class, number, number_year, date, title from work where act_id=?", (act_id,)).fetchone()
    if not w:
        return False
    tc, num, yr, pub, title = w
    rows = [e for e in _key_events(con, tc, num, yr) if e[8] == by_act_id]
    if not rows:
        return False
    far, _, _ = _event_rule(con, act_id, tc, num, yr, pub, title)
    return any(not far(e) for e in rows)


def status_at(con, act_id, date, act_date=None):
    """Status of a work on a date (YYYY-MM-DD), with evidence. Uses express events only; never claims certainty.
    act_date: the act's own date when the caller knows it (e.g. "décret n° 57-2015 du 24 mars 2015" in the question). The same number and
    year can be two decrees (two series, measured 24 Nov); the index keeps one work per number, so the date given by the user decides
    which events belong to the act asked about."""
    w = con.execute("select type_class, number, number_year, date, title from work where act_id=?", (act_id,)).fetchone()
    if not w:
        return {"status": "unknown", "evidence": ["act not in index"]}
    tc, num, yr, pub, title = w
    if act_date and act_date[:4] == str(yr) if yr else False:
        pub = act_date
    if pub and date < pub:
        return {"status": "not_yet_published", "evidence": [f"published {pub}"]}
    ev = _key_events(con, tc, num, yr)
    far, ambiguous, sib = _event_rule(con, act_id, tc, num, yr, pub, title)
    homonyms = [e for e in ev if far(e) and e not in ambiguous]
    ev = [(("repeals_articles" if e[0] == "repeals" and (e[6] or "").strip() else e[0]),) + tuple(e[1:4]) + ((e[6] or "").strip(),) for e in ev if not far(e)]
    before = [e for e in ev if e[2] and e[2] <= date]
    rep = [e for e in before if e[0] == "repeals"]
    if rep:
        return {"status": "repealed", "evidence": [f"{e[0]} by {e[1]} ({e[2]}, {e[3]})" for e in rep]}
    part = [e for e in before if e[0] == "repeals_contrary"]
    if part:
        return {"status": "partly_repealed_contrary_provisions", "evidence": [f"contrary provisions repealed by {e[1]} ({e[2]}, {e[3]})" for e in part]
                + [f"{e[0]} by {e[1]} ({e[2]})" for e in before if e[0] in ("amends", "completes")]
                + [f"article {e[4]} repealed by {e[1]} ({e[2]})" for e in before if e[0] == "repeals_articles"]}
    if before:
        return {"status": "amended", "evidence": [(f"article {e[4]} repealed by {e[1]} ({e[2]}, {e[3]})" if e[0] == "repeals_articles" else f"{e[0]} by {e[1]} ({e[2]}, {e[3]})") for e in before]}
    note = [f"NOTE: {e[0]} by {e[1]} concerns an act with the same number dated {e[4]} (this act is dated {pub})" for e in homonyms]
    note += [f"NOTE: {e[0]} by {e[1]} ({e[2]}) cites this number without a date and its title matches none of the acts that bear it: applied "
             "to none" if UNKNOWN in (e[7] or "") else f"NOTE: {e[0]} by {e[1]} ({e[2]}) cites this number " + (f"with the date {e[4]}, shared by two "
             "acts" if e[4] else "without a date") + f"; {len(sib)} acts bear it; applied to {plain_id(act_id)} only" for e in ambiguous if e[2] and e[2] <= date]
    return {"status": "presumed_in_force", "evidence": ["no repeal or amendment found in the index up to this date (index coverage is partial)"] + note}


if __name__ == "__main__":
    main()
