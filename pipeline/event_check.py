"""Check every change event of the status engine with fixed rules (no AI), after legal_graph.py (25 Nov 2026).
Why: an independent judge found only 25/40 existing events correct (repeals 15/25): the acting act was wrong (a table of contents, a
neighbouring text in the same issue, an id without a year reused across issues, another act with the same number) or the target was
another act with the same number. A failed event is NOT deleted: its kind gets the suffix "_unverified", so the status engine (which reads
only repeals / repeals_contrary / amends / completes) no longer states it, and the reason is kept in event.method.
Rules:
  R1 the acting act has a year (ids "...-None" are reused across issues);
  R2 sonnet-article events: the quoted clause is found in the acting act's OWN text (act_text after the D5 cut), spaces/digits normalised.
     If it is not there but IS on a page of the same Gazette issue, the change is real (the target's status stands) but the acting act
     is uncertain (another act with the same number, a neighbouring text): kept, method notes "acting act uncertain" and the page.
     Found nowhere in the issue = unverified. (status_check 25 Nov: requiring the own text lost 10 true repeals of 100.)
  R3 the acting text is not a table of contents (many dotted leaders / page numbers): same issue-level fallback as R2;
  (Target homonyms are handled at question time by legal_graph.status_at's 3-day date check, which uses the date the user gives.)
Usage: python3 event_check.py [path/to/legal_graph.sqlite]   (default: the live one). Prints counts by rule and kind.
"""
import collections, json, os, re, sqlite3, sys
from datetime import date

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
KINDS = ("repeals", "repeals_contrary", "amends", "completes")
TOC = re.compile(r"\.{4,}|…{2,}|(?:\.\s){4,}")
CONTRARY = re.compile(r"contraires?|تتعارض|المخالفة|مخالفة|المنافية|تخالف", re.I)
REPLACE_TARGET = re.compile(r"(?:abroge|abrogeant|abrogé)e?s?\s+et\s+rempla\w*\s+(?:le|la|l['’]|les)\s*(?:loi|décret|decret|arrêté|arrete|ordonnance|décision)"
                            r"|(?:يلغي|تلغى|يلغى|تلغي)\s*و\s*(?:يحل|تحل)\s+محل\s+(?:ال)?(?:مرسوم|مقرر|قانون|أمر|قرار)", re.I)
ACTOR_VERB = re.compile(r"abrogeant|(?:الذي|التي|و)?\s*(?:يلغي|يلغى|تلغي)\s*و\s*(?:يحل|تحل)\s+محل", re.I)
ANY_REPEAL = re.compile(r"abrog|تلغى|تلغي|يلغي|يلغى|يُلغى|تُلغى|ألغي|rapport", re.I)
PASSIVE = re.compile(r"\b(?:est|sont)\s+abrog", re.I)
ACTNUM = re.compile(r"(?<!\d)(\d{1,5})\s*[-/.–]\s*(\d{1,5})(?!\d)|(?:n°|N°|رقم)\s*0*(\d{1,5})(?!\d)")


def cites_target_as_actor(q, n, y):
    q = (q or "").translate(DIG)
    v = ACTOR_VERB.search(q)
    if not v or PASSIVE.search(q) or not str(y).isdigit():
        return False
    yy, tn = str(y)[-2:], str(n).lstrip("0") or "0"
    m = re.search(rf"(?<!\d)0*{tn}\s*[-/.–]\s*(?:{y}|{yy})(?!\d)|(?<!\d)(?:{y}|{yy})\s*[-/.–]\s*0*{tn}(?!\d)", q)
    if not m or m.start() > v.start() or ANY_REPEAL.search(q[:m.start()]):
        return False
    after = {g.lstrip("0") or "0" for mm in ACTNUM.finditer(q[v.end():]) for g in mm.groups() if g}
    return bool(after) and tn not in after


PARTIAL_TITLE = re.compile(r"certaines\s+dispo\w*|l['’]article|les articles|des articles|بعض\s+(?:أحكام|ترتيبات|مواد)|المادة|المواد", re.I)


def norm(s):
    s = re.sub(r"[-‐]\s*\n\s*", "", s or "").translate(DIG)
    return re.sub(r"[\W_]+", "", s.lower())


def is_toc(text):
    lines = [l for l in (text or "").split("\n") if l.strip()]
    if len(lines) < 6:
        return False
    return sum(bool(TOC.search(l)) for l in lines) / len(lines) > 0.25


def days(a, b):
    try:
        return abs((date.fromisoformat(a) - date.fromisoformat(b)).days)
    except (TypeError, ValueError):
        return None


def main():
    db = sys.argv[1] if len(sys.argv) > 1 else os.path.join(D, "legal_graph.sqlite")
    c = sqlite3.connect(db)
    for rid, meth in c.execute("select rowid, method from event where method like '% | reclassified: %'").fetchall():
        m = re.search(r" \| reclassified: (\w+) -> \w+[^|]*", meth)
        c.execute("update event set kind=?, method=? where rowid=?", (m.group(1), meth[:m.start()] + meth[m.end():], rid))
    c.execute("update event set kind=replace(kind,'_unverified','') where method like '% | unverified:%'")
    for tag in (" | unverified:", " | acting act uncertain", " | reclassified:"):
        c.execute("update event set method=substr(method,1,instr(method,?)-1) where instr(method,?)>0", (tag, tag))
    works = collections.defaultdict(list)
    twin = {}
    for aid, tc, n, y, d, tw in c.execute("select act_id, type_class, number, number_year, date, twin_act_id from work"):
        works[(tc, str(n), str(y))].append((aid, d)); twin[aid] = tw

    def distinct(cands):
        """Acts sharing a number, with the two language editions of ONE text counted once (twins, or FR/AR dated within 3 days)."""
        groups = []
        for a, d in cands:
            for g in groups:
                if any(twin.get(a) == b or twin.get(b) == a or (a[:2] != b[:2] and d and db and days(d, db) is not None and days(d, db) <= 3)
                       for b, db in g):
                    g.append((a, d)); break
            else:
                groups.append([(a, d)])
        return groups
    text = {}
    G = sqlite3.connect(f"file:{os.path.join(D, 'gazette.sqlite')}?mode=ro", uri=True)
    wfile = {a: f for a, f in c.execute("select act_id, file from work")}
    issue_cache = {}

    def issue_page(aid, qn):
        """Page of the acting act's issue where the normalised clause occurs, or None."""
        f = wfile.get(aid)
        if not f:
            return None
        if f not in issue_cache:
            if len(issue_cache) > 40:
                issue_cache.clear()
            issue_cache[f] = [(p, norm(t)) for p, t in G.execute("select page, text from page where file=? order by page", (f,))]
        for p, nt in issue_cache[f]:
            if qn in nt:
                return f, p
        whole = "".join(nt for _, nt in issue_cache[f])
        return (f, None) if qn in whole else None

    def anywhere_page(q, qn):
        """Any Gazette page where the clause is printed (the acting id may point to another act with the same number, in another
        issue): 8 longest words of the clause as an FTS query, then the normalised clause checked on each candidate page."""
        words = sorted({w for w in re.findall(r"\w{4,}", (q or "").translate(DIG)) if not w.isdigit()}, key=len, reverse=True)[:8]
        if len(words) < 3:
            return None
        try:
            cand = G.execute("select file, page from pages_fts where pages_fts match ? limit 30", (" AND ".join(f'"{w}"' for w in words),)).fetchall()
        except sqlite3.OperationalError:
            return None
        for f, p in cand:
            t = G.execute("select text from page where file=? and page=?", (f, p)).fetchone()
            if t and qn in norm(t[0]):
                return f, p
        return None

    stats = collections.Counter(); upd = []; note = []; kupd = []
    title = {a: t for a, t in c.execute("select act_id, title from work")}
    evs = c.execute("select rowid, kind, act_id, target_class, target_number, target_year, source, method, target_date from event where kind in (?,?,?,?)", KINDS).fetchall()
    evs.sort(key=lambda e: wfile.get(e[2]) or "")
    for rowid, kind, aid, tc, n, y, src, meth, td in evs:
        reason = None; uncertain = None
        try:
            q = json.loads(src).get("quote") if (meth or "").startswith("sonnet-article") and src and src.startswith("{") else None
        except json.JSONDecodeError:
            q = None
        qn = norm(q); core = (qn[:80] if len(qn) >= 40 else qn) if qn else ""
        if aid not in text:
            text[aid] = (c.execute("select text from act_text where act_id=?", (aid,)).fetchone() or [""])[0]
        own = bool(core) and core in norm(text[aid])
        if aid.endswith("-None") and not own:
            reason = "R1 acting act without a year"
        elif is_toc(text[aid]) and not own:
            reason = "R3 acting text is a table of contents"
        elif core and not own:
            reason = "R2 quoted clause not in the acting act's own text"
        if reason and core:
            hit = issue_page(aid, core) or anywhere_page(q, core)
            if hit:
                uncertain = f"acting act uncertain ({reason.split(' ', 1)[0]}): clause found in {hit[0]}" + (f" p.{hit[1]}" if hit[1] else "")
                reason = None
        if not reason and kind in ("repeals", "repeals_contrary") and q and cites_target_as_actor(q, n, y):
            reason = "R8 the quote cites the target as the author of another repeal"
        newkind = None
        if not reason and kind == "repeals":
            if q and CONTRARY.search(q) and not REPLACE_TARGET.search(q):
                newkind = ("repeals_contrary", "R7 contrary-provisions clause: only the contrary provisions are repealed")
            elif (meth or "").startswith("title wording") and PARTIAL_TITLE.search(title.get(aid) or ""):
                newkind = ("amends", "R6 the acting title repeals only some provisions or articles")
        stats[(kind, reason or (newkind[1][:2] + " reclassified" if newkind else "kept, acting act uncertain" if uncertain else "kept"))] += 1
        if newkind and not reason:
            note.append((f"{meth} | reclassified: {kind} -> {newkind[0]} ({newkind[1]})" + (f" | {uncertain}" if uncertain else ""), rowid))
            kupd.append((newkind[0], rowid)); continue
        if reason:
            upd.append((kind + "_unverified", f"{meth} | unverified: {reason}", rowid))
        elif uncertain:
            note.append((f"{meth} | {uncertain}", rowid))
    c.executemany("update event set kind=?, method=? where rowid=?", upd)
    c.executemany("update event set method=? where rowid=?", note)
    c.executemany("update event set kind=? where rowid=?", kupd); c.commit()
    tot = collections.Counter()
    for (k, r), v in sorted(stats.items()):
        print(f"{k:18s} {r:70s} {v}"); tot[r] += v
    print("total:", dict(tot), "->", db)


if __name__ == "__main__":
    main()
