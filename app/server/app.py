"""Sanad · سند — local server for the citizen app (works with NO internet and NO cloud account).

Everything is read-only SQLite built by the Gazette pipeline (ocr-test-2026-11-21/rebuild_all.sh):
  gazette.sqlite (page text) · acts.sqlite (act index, FR<->AR twins) · legal_graph.sqlite (articles, events, status_at)
  graph.sqlite (law graph: references, amendments, repeals) · search-norm.sqlite (normalised word index) · lexicon-fr-ar.json
  findings/verified.jsonl (errors of the Gazette confirmed on the page images) · answer-bank/answers (prepared, verified answers)
Page images are rendered on demand from the original PDFs (pdftoppm) and cached.

Ask modes (the answer always says which one was used):
  prepared   the question matches a prepared answer (written by the AI assistant before 28 Nov, numbers checked) -> replayed
  texts      no AI: the acts named in the question with their status on the date, the articles that match the question's words,
             and the best pages of the Gazette. Nothing is written by a model in this mode.
Run: uv run --with fastapi --with uvicorn --with snowballstemmer --with numpy --with pillow python server/app.py [--port 8765]
"""
import argparse, collections, functools, glob, io, json, os, re, sqlite3, subprocess, sys, threading, time, unicodedata
from datetime import date as _date

PIPE = os.environ.get("SANAD_PIPE") or os.path.expanduser("~/Desktop/ai4good-uae-hackathon/aws-sandbox-2026-11/ocr-test-2026-11-21")
sys.path.insert(0, PIPE)
import legal_graph
from live_view import live_articles
from textnorm import tokens
from legal_agent import parse_question, rrf, STOPW

from fastapi import Body, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
FIND = os.environ.get("SANAD_FINDINGS") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/04-analyse/findings")
CORPUS = os.environ.get("SANAD_CORPUS") or os.path.expanduser("~/Desktop/aiokay/data")
BANK = os.path.join(PIPE, "answer-bank")
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
CACHE = os.environ.get("SANAD_CACHE") or os.path.expanduser("~/.cache/sanad-app/pages")
os.makedirs(CACHE, exist_ok=True)


def db(name):
    c = sqlite3.connect(f"file:{os.path.join(D, name)}?mode=ro", uri=True, check_same_thread=False)
    return live_articles(c) if name == "legal_graph.sqlite" else c


class _PerThread:
    """One read-only connection per thread for each database. One connection shared by the server's threads failed when two
    requests used it at once: /api/page answered 500 ("'NoneType' object is not subscriptable" on a count) while the page's other
    requests ran (final review, 26 Nov). Same interface as a connection for what the app uses (execute)."""
    def __init__(self, name):
        self.name, self.tl = name, threading.local()

    def _c(self):
        c = getattr(self.tl, "c", None)
        if c is None:
            c = self.tl.c = db(self.name)
        return c

    def execute(self, *a):
        return self._c().execute(*a)

    def __getattr__(self, k):
        return getattr(self._c(), k)


A, G, L, N, GR = (_PerThread(n) for n in ("acts.sqlite", "gazette.sqlite", "legal_graph.sqlite", "search-norm.sqlite", "graph.sqlite"))
LEX = json.load(open(os.path.join(D, "lexicon-fr-ar.json"))); LEX = {**LEX["fr2ar"], **LEX["ar2fr"]}
PDF = {os.path.basename(p): p for p in glob.glob(os.path.join(CORPUS, "**", "*.pdf"), recursive=True)}
CANON = {}
for nid, ids in GR.execute("select node_id, act_ids from node"):
    for x in ids.split(","):
        CANON[x] = nid
ISSUE = {f: (iss, y, pd) for f, iss, y, pd in L.execute("select file, issue, year, pub_date from issue")}


def _landmarks():
    """First and latest issue of each edition (file, issue as indexed, its first number, date, pages), read once from the
    issue table. Shown on the home page and in the footer: the archive's own front pages and dates, never typed by hand."""
    out = {}
    for ed in ("fr", "ar"):
        rows = [r for r in L.execute("select file, issue, pub_date, pages from issue where edition=? and pub_date like '____-__-__'", (ed,))
                if r[0] in PDF and re.match(r"\d", str(r[1] or ""))]
        def key(r):
            m = re.match(r"\d+", str(r[1] or ""))
            return (int(m.group()) if m else 0, r[2], r[0])
        rows.sort(key=key)
        pick = lambda r: {"file": r[0], "issue": str(r[1]), "number": key(r)[0], "date": r[2], "pages": r[3]}
        if rows:
            out[ed] = {"first": pick(rows[0]), "last": pick(rows[-1])}
    return out


LANDMARKS = _landmarks()

app = FastAPI(title="Sanad")
from fastapi.middleware.gzip import GZipMiddleware
app.add_middleware(GZipMiddleware, minimum_size=1000, compresslevel=6)


def fold(s):
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[إأآا]", "ا", s).replace("ى", "ي").replace("ة", "ه")
    return re.sub(r"[^\w؀-ۿ]+", " ", s).strip()


from titles import clean_title


from article_search import QSTOP as _QSTOP, AR as _ARTDB, SYN as _SYN

WH = {"quand": "when", "comment": "how", "combien": "howmany", "pourquoi": "why", "qui": "who", "où": "where", "ou": None,
      "متى": "when", "كيف": "how", "كم": "howmany", "لماذا": "why", "من": None, "أين": "where", "اين": "where"}


def qkey(q):
    """Normalised key of a question: accents, case, punctuation and the words in parentheses removed, stop words dropped, words stemmed
    (textnorm.tokens). Returns (content words, numbers, question words)."""
    s = re.sub(r"\([^)]*\)", " ", q)
    low = fold(s).split()
    wh = frozenset(WH[w] for w in low if WH.get(w))
    nums = frozenset(re.findall(r"\d+", s.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))))
    toks = frozenset(t for t in tokens(s) if t not in STOPW and t not in _QSTOP and len(t) > 1 and not t.isdigit())
    return toks, nums, wh


def answer_end_ok(a):
    a = a.rstrip()
    return bool(re.search(r"[.!?؟»)\]*]$", a)) and a.count("«") == a.count("»")


def trim_cut(a):
    """A stored answer cut by the model's length limit: keep its complete lines only (the cut last line goes, and so does a heading
    or a list intro left with nothing under it). Measured on v4: answers 16, 52 and 54 each lose one partial line."""
    lines = a.rstrip().split("\n")[:-1]
    while lines and (not lines[-1].strip() or lines[-1].lstrip().startswith("#") or lines[-1].rstrip().endswith((":", "：")) or re.fullmatch(r"\s*[-*]\s*\*\*[^*]+\*\*:?\s*", lines[-1])):
        lines.pop()
    head = "\n".join(lines).rstrip()
    return head if len(head) > 200 and head.count("«") == head.count("»") else ""


BANKQ = []
_seen = set()


from status_refresh import refresh as _refresh_status, keep_cited
_TODAY = time.strftime("%Y-%m-%d")
STATUS_REFRESHED, STATUS_HIDDEN = [], [0]


def _add(t):
    if t.get("status_lines"):
        new, k = _refresh_status(t["status_lines"], L, _TODAY)
        if k:
            t = dict(t, status_lines=new); STATUS_REFRESHED.append(t.get("id"))
        new, k = keep_cited(t["status_lines"], t["answer"], t.get("sources"), L)
        if k:
            t = dict(t, status_lines=new); STATUS_HIDDEN[0] += k
    if not answer_end_ok(t["answer"]):
        cut = trim_cut(t["answer"])
        if not cut:
            return
        t = dict(t, answer=cut, cut=True)
    BANKQ.append((fold(t["question"]), qkey(t["question"]), t))


for d in ("answers-v4", "answers"):
    for fp in sorted(glob.glob(os.path.join(BANK, d, "*.json"))):
        t = json.load(open(fp))
        if t["id"] in _seen:
            continue
        _seen.add(t["id"]); _add(t)
_EXCL = {int(k) for k in (json.load(open(os.path.join(BANK, "bank-exclusions.json"))) if os.path.exists(os.path.join(BANK, "bank-exclusions.json")) else {})
         if k.isdigit()}
_J = os.path.join(BANK, "final-x2-judge.jsonl")
if os.path.exists(_J):
    _ok = {j["id"] for j in map(json.loads, open(_J)) if j["verdict"] in ("CORRECT", "CORRECT_REFUSAL", "PREMISE_CORRECTED")
           and not j.get("side_error") and j.get("lang_ok") is not False}
    for i in sorted(_ok):
        fp = os.path.join(BANK, "answers-final-x2", f"{i:03d}.json")
        if os.path.exists(fp) and i not in _seen and i not in _EXCL:
            t = json.load(open(fp)); t["judged"] = "independent judge: correct"; _seen.add(i); _add(t)
_J = os.path.join(BANK, "v3c-judge.jsonl")
if os.path.exists(_J):
    _ok = {j["id"] for j in map(json.loads, open(_J)) if j["verdict"] in ("CORRECT", "CORRECT_REFUSAL", "PREMISE_CORRECTED") and not j.get("side_error")}
    for i in sorted(_ok):
        fp = os.path.join(BANK, "answers-v3c", f"{i:03d}.json")
        if os.path.exists(fp) and i not in _seen and i not in _EXCL:
            t = json.load(open(fp)); t["judged"] = "independent judge: correct"; _seen.add(i); _add(t)

MATCH_MIN, NEAR_MIN, MATCH_MIN_BULK = 0.75, 0.5, 0.8


def bank_match(q, near=False, strict=False):
    """The prepared answer for this question, if one was prepared for the same question. Same question = same words once accents,
    punctuation, parentheses, stop words and word endings are set aside (Jaccard >= 0.75 on the content words), the same numbers and
    the same question words. near=True also returns up to 2 close questions (0.5 <= score < 0.75) to offer as a link.
    Every content word of the prepared question must also be in the asked one (a missing word may be the subject: "Quel texte organise
    cette Cour ?" lost "comptes" and matched the Cour des comptes at 0.75; review of 26 Nov) when strict=True (a later turn of a
    conversation with no model to rewrite it) and always for a prepared REFUSAL (a near question may be answerable: "ما هو قانون الجمعيات
    المعمول به؟" matched the refusal about Algeria's law at 0.8). Such a near miss is offered as a close question instead."""
    fq = fold(q); kq, nq, wq = qkey(q)
    best, score, top, close = None, 0.0, 0.0, []
    for fb, (kb, nb, wb), t in BANKQ:
        if fb == fq:
            return (t, 1.0, []) if near else (t, 1.0)
        if nq != nb or wq != wb or not kq or not kb:
            continue
        j = len(kq & kb) / len(kq | kb)
        if min(len(kq), len(kb)) < 3:
            j = min(j, 0.74)
        whole = kb <= kq or not (strict or t.get("refused"))
        if whole and j >= (MATCH_MIN_BULK if t.get("bank") else MATCH_MIN) and j > score:
            best, score = t, j
        elif not whole and j >= NEAR_MIN:
            j = min(j, 0.74)
        top = max(top, j)
        if j >= NEAR_MIN:
            close.append((j, t))
    hit = (best, score) if best else (None, top)
    if not near:
        return hit
    close = [t["question"] for j, t in sorted(close, key=lambda x: -x[0]) if t is not best and t["verify"]["ok"]][:2]
    return hit[0], hit[1], ([] if hit[0] else close)


BANK_CHECK, _dup = {}, collections.Counter()
for _set in ("bulk1", "bulk2"):
    _acc = os.path.join(BANK, f"accepted-answers-{_set}.json")
    if not os.path.exists(_acc):
        continue
    _A = json.load(open(_acc))
    for _i in sorted(_A["accepted_ids"], key=lambda x: int(x)):
        _fp = os.path.join(BANK, _A["dir"], f"{_i}.json")
        if not os.path.exists(_fp):
            continue
        _t = json.load(open(_fp))
        if _t["id"] in _seen or str(_t["id"]) in _seen:
            continue
        _seen.add(str(_t["id"]))
        if bank_match(_t["question"])[0] is not None:
            _dup[_set] += 1
            continue
        _t["bank"] = _set; _add(_t)
    _J = os.path.join(BANK, f"{_set}-judge.jsonl")
    if os.path.exists(_J):
        _v = collections.Counter(json.loads(l)["verdict"] for l in open(_J) if l.strip())
        BANK_CHECK[_set] = {"n": sum(_v.values()), "correct": _v["CORRECT"], "partial": _v["PARTIAL"], "wrong_refusal": _v["WRONG_REFUSAL"],
                            "wrong": sum(_v.values()) - _v["CORRECT"] - _v["PARTIAL"] - _v["WRONG_REFUSAL"]}


STATUS_KEYS = {"repealed", "partly_repealed_contrary_provisions", "amended", "presumed_in_force", "not_yet_published", "unknown"}


_TEN = {"m": None, "d": {}}


def title_en(aid, twin=None):
    """28 Nov (E1): the English title of an act, only when it passed three readings (Haiku translation, Sonnet review, number rule);
    an Arabic act uses its French twin's. Re-read when titles_en.sqlite changes."""
    p = os.path.join(D, "titles_en.sqlite")
    try:
        m = os.stat(p).st_mtime
    except OSError:
        return None
    if _TEN["m"] != m:
        try:
            c = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
            _TEN["d"] = dict(c.execute("select act_id, title_en from t where status='accepted'").fetchall()); c.close(); _TEN["m"] = m
        except sqlite3.Error:
            return None
    return _TEN["d"].get(aid) or (_TEN["d"].get(twin) if twin else None)


def act_card(aid, when=None):
    w = L.execute("select act_id, edition, type_class, number, number_year, date, title, file, page, issue, twin_act_id from work where act_id=?", (aid,)).fetchone()
    if not w:
        return None
    st = legal_graph.status_at(L, aid, when or time.strftime("%Y-%m-%d"))
    a = A.execute("select issuer, sector from act where act_id=?", (aid,)).fetchone() or (None, None)
    return {"act_id": w[0], "edition": w[1], "type": w[2], "number": w[3], "year": w[4], "date": w[5], "title": clean_title(w[6]), "file": w[7],
            "page": w[8], "issue": w[9], "twin": w[10], "status": st["status"], "evidence": st["evidence"][:4], "on": when,
            "issuer": a[0], "sector": a[1], "pub_date": ISSUE.get(w[7], (None, None, None))[2], "title_en": title_en(w[0], w[10])}


def events_of(aid):
    """Life of an act: its publication and the dated events that apply to it (same homonym rule as legal_graph.status_at)."""
    w = L.execute("select type_class, number, number_year, date, file, page from work where act_id=?", (aid,)).fetchone()
    if not w:
        return [], []
    tc, num, yr, pub, f, p = w
    rows = L.execute("select e.kind, e.act_id, coalesce(e.date, wa.date), e.source, e.target_date, e.target_article, sc.verdict, wa.file, wa.page, wa.title, e.method "
                     "from event e left join subject_check sc on sc.act_id=e.act_id and sc.target_class=e.target_class and sc.target_number=e.target_number "
                     "and sc.target_year=e.target_year and sc.target_date is e.target_date left join work wa on wa.act_id=e.act_id "
                     "where e.target_class=? and e.target_number=? and e.target_year=? and e.kind in ('repeals','repeals_contrary','amends','completes') "
                     "order by e.date", (tc, num, yr)).fetchall()

    def gap(td):
        try:
            return abs((_date.fromisoformat(td) - _date.fromisoformat(pub)).days) if td and pub else 0
        except ValueError:
            return 0
    sib = L.execute("select act_id, date from work where type_class=? and number=? and number_year=? and edition=(select edition from work "
                    "where act_id=?)", (tc, num, yr, aid)).fetchall()
    tw = (L.execute("select twin_act_id from work where act_id=?", (aid,)).fetchone() or (None,))[0]
    tw_sib = L.execute("select act_id, date from work where type_class=? and number=? and number_year=? and edition=(select edition from work "
                       "where act_id=?)", (tc, num, yr, tw)).fetchall() if tw else []
    tw_sib = tw_sib if any(a == tw for a, _ in tw_sib) else []
    rule = getattr(legal_graph, "split_decide", None)

    def elsewhere(td, verdict, method):
        r = rule(sib, aid, td, method, tw, tw_sib) if rule else None
        if r is not None:
            return not r
        return gap(td) > 3 and verdict != "SAME"
    iss = ISSUE.get(f, (None, None, None))
    life = [{"kind": "dated", "date": pub, "by": aid, "file": f, "page": p},
            {"kind": "published", "date": iss[2], "issue": iss[0], "by": aid, "file": f, "page": p}]
    other = []
    seen = set()
    for kind, by, d, src, td, art, verdict, bf, bp, bt, meth in rows:
        here = not elsewhere(td, verdict, meth)
        if by == aid or (here, kind, by, art) in seen:
            continue
        seen.add((here, kind, by, art))
        dsrc = "act"
        if not d and bf in ISSUE and ISSUE[bf][2]:
            d, dsrc = ISSUE[bf][2], "issue"
        if d and pub and d < pub:
            continue
        e = {"kind": kind, "date": d, "date_source": dsrc if d else None, "by": by, "article": art, "quote": (src or "")[:400],
             "file": bf, "page": bp, "by_title": clean_title(bt or "")[:160]}
        (life if here else other).append(e)
    grouped = {}
    for e in life[2:]:
        g = grouped.setdefault((e["kind"], e["by"]), dict(e, articles=[]))
        if e["article"] is not None and str(e["article"]) not in g["articles"]:
            g["articles"].append(str(e["article"]))
    for g in grouped.values():
        g["articles"].sort(key=lambda x: (len(x), x)); g.pop("article", None)
    life = life[:2] + sorted(grouped.values(), key=lambda e: (e["date"] is None, e["date"] or ""))
    return life, other


def page_meta(f, p):
    iss = ISSUE.get(f, (None, None, None))
    return {"file": f, "page": p, "lang": "ar" if re.search(r"-ar(?:-[a-z0-9]+)?\.pdf$", f) else "fr", "issue": iss[0], "year": iss[1], "pub_date": iss[2]}


def best_excerpt(text, q, n=420):
    qt = set(t for t in tokens(q) if t not in STOPW)
    paras = [x for x in re.split(r"\n\s*\n|(?<=[.;:])\n", text) if len(x.strip()) > 40] or [text]
    best = max(paras, key=lambda x: len(qt & set(tokens(x))))
    return re.sub(r"\s+", " ", best).strip()[:n]


def word_pages(q, translate=False, n=40):
    toks = [t for t in dict.fromkeys(tokens(q)) if t not in STOPW and len(t) > 1]
    if translate:
        toks = list(dict.fromkeys(a for t in toks for a, d in LEX.get(t, [])[:2] if d >= 0.3))
    if not toks:
        return []
    fts = " OR ".join(f'"{t}"' for t in toks[:50])
    try:
        return [tuple(r) for r in N.execute("select file, page from pages_norm where pages_norm match ? order by bm25(pages_norm) limit ?", (fts, n))]
    except sqlite3.OperationalError:
        return []


from article_search import article_hits as _article_hits


def article_hits(q, n_acts=4):
    return _article_hits(q, n_acts, frozenset(STOPW))


def best_articles(aid, q, k=3):
    qt = set(t for t in tokens(q) if t not in STOPW)
    arts = L.execute("select art_no, label, page, text from article where act_id=? order by rowid", (aid,)).fetchall()
    sc = sorted(arts, key=lambda r: -len(qt & set(tokens(r[3]))))[:k]
    return [{"no": r[0], "label": r[1], "page": r[2], "text": mask_ids(re.sub(r"\s+", " ", r[3]).strip()[:900]), "match": len(qt & set(tokens(r[3])))} for r in sc if qt & set(tokens(r[3]))]


DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
NUMQ = re.compile(r"(?<![\d/.\-–])(\d{1,5})\s*[-–/]\s*(\d{1,5})(?![\d]|\s*[-–/.]\s*\d)")
TYPEQ = [("loi", r"\bloi\b|\blaw\b|قانون"), ("ordonnance", r"\bordonnance|\bordinance|أمر قانوني|الأمر القانوني|امر قانوني"),
         ("décret", r"\bd[ée]cret|\bdecree|مرسوم"), ("arrêté", r"\barr[êe]t[ée]|مقرر"), ("décision", r"\bd[ée]cision|قرار"),
         ("circulaire", r"\bcirculaire|\bcircular|تعميم"), ("délibération", r"\bd[ée]lib[ée]ration|مداولة")]
TYPE_RANK = {"loi": 0, "ordonnance": 1, "décret": 2, "arrêté": 3, "décision": 4, "circulaire": 5, "délibération": 6}


def number_pairs(q):
    """(number, year) pairs written in the question, in either order. A 4-digit part between 1959 and 2030 is the year; a 2-digit
    first part is an old-style year ("64-098" = 1964, n° 98)."""
    t = q.translate(DIGITS); out = []
    for m in NUMQ.finditer(t):
        a_, b_ = m.group(1), m.group(2)
        for n, y in ((b_, a_), (a_, b_)):
            if len(y) == 4 and 1959 <= int(y) <= 2030 and not (len(n) == 4 and 1959 <= int(n) <= 2030):
                out.append((n.lstrip("0") or "0", y))
        if not out and len(a_) == 2 and len(b_) >= 2:
            out.append((b_.lstrip("0") or "0", ("19" if int(a_) > 40 else "20") + a_))
    return list(dict.fromkeys(out))


def number_acts(q, ui=None):
    """Acts whose number and year are written in the question, the type named in the question first, then laws before decrees..."""
    pairs = number_pairs(q)
    if not pairs:
        return []
    low = q.lower()
    want = [k for k, rx in TYPEQ if re.search(rx, low)]
    qlang = ui if ui in ("ar", "fr") else ("ar" if re.search(r"[\u0600-\u06FF]", q) else "fr")
    rows = []
    for n, y in pairs:
        cands = {n, n.zfill(3), y[2:] + n.zfill(3)}
        rows += L.execute(f"select act_id, type_class, edition from work where number_year=? and number in ({','.join('?' * len(cands))})",
                          (y, *cands)).fetchall()
    rows = list(dict.fromkeys(rows))
    if want:
        named = [r for r in rows if r[1] in want]
        rows = named or rows
    rows.sort(key=lambda r: (r[1] not in want, TYPE_RANK.get(r[1], 9), r[2] != qlang))
    return [r[0] for r in rows]


def only_number(q):
    """True when the question is just an act number, with or without its type ("2004-017", "loi n° 2004-017", "القانون رقم 017-2004")."""
    t = NUMQ.sub(" ", q.translate(DIGITS).lower())
    for _, rx in TYPEQ:
        t = re.sub(rx, " ", t)
    t = re.sub(r"n\s*[°º]|\bno\b|\bnum[ée]ro\b|\borganique\b|\bdu\b|\bde\b|\bla\b|رقم|النظامي|ال|[^\w]+", " ", t)
    return not t.strip()


_TL = threading.local()


def _vocab():
    """One connection per thread for the word counts (the shared one returned None when two questions came at once)."""
    c = getattr(_TL, "vocab", None)
    if c is None:
        c = sqlite3.connect(f"file:{os.path.join(D, 'articles-fts.sqlite')}?mode=ro", uri=True)
        c.execute("create virtual table if not exists temp.artvocab using fts5vocab(main, art, row)")
        _TL.vocab = c
    return c


@functools.lru_cache(50000)
def _doc_freq(t):
    r = _vocab().execute("select doc from temp.artvocab where term=?", (t,)).fetchone()
    return (r[0] or 0) if r else 0


def known_words(q):
    """(words of the question found in the articles at least 3 times, content words). Everyday words the app maps count as known."""
    qt = [t for t in dict.fromkeys(tokens(q)) if t not in STOPW and t not in _QSTOP and len(t) > 1]
    low = q.lower()
    syn = {k for k in _SYN if k in low}
    known = sum(1 for t in qt if _doc_freq(t) >= 3 or any(t in tokens(k) for k in syn))
    return known, len(qt)


SOURCE_KB = {"timeline": "timeline", "verified_findings": "findings", "entity_file": "entity", "act_status": "status"}


def doc_name(f):
    """A readable name from a file name: '202311091228-OAPI-Accord-Bangui-revise-2015.pdf' -> 'OAPI Accord Bangui revise 2015'."""
    n = re.sub(r"\.(pdf|txt|json|md)$", "", os.path.basename(f), flags=re.I)
    n = re.sub(r"^\d{10,14}-", "", n); n = re.sub(r"^\d{1,3}_", "", n); n = re.sub(r"[_ ](Fr|FR|Ar|AR)$", "", n)
    n = re.sub(r"[_]+", " ", n); n = re.sub(r"(?<=[A-Za-z])-(?=[A-Za-z])", " ", n)
    return re.sub(r"\s+", " ", n).strip(" -")


def source_info(x):
    """What a prepared-answer source is, for a readable label (never a raw file name on screen)."""
    if not isinstance(x, dict):
        return {"type": "kb", "kb": "other", "name": str(x)}
    s, k = str(x.get("source") or ""), str(x.get("kind") or "")
    out = {k2: x.get(k2) for k2 in ("page", "act", "articles")}
    out["file"] = s
    if s in ISSUE:
        return dict(out, type="gazette", issue=ISSUE[s][0], pub_date=ISSUE[s][2])
    if s.startswith("mauritanie-jo"):
        return dict(out, type="gazette")
    if s.lower().endswith(".pdf"):
        return dict(out, type="doc", name=doc_name(s), has_page=bool(x.get("page")) and s in PDF)
    if k == "ige_mr_legal_text":
        return dict(out, type="ige_text", name=doc_name(s), lang="ar" if re.search(r"[_ ](Ar|AR)\.txt$", s) else "fr", page=None)
    if k == "ige_mr_page":
        return dict(out, type="ige_page", url=s if s.startswith("http") else "", page=None)
    return dict(out, type="kb", kb=SOURCE_KB.get(k, "other"), name=doc_name(s), page=None)


CARDS_DB, SOURCES_DB = os.path.join(D, "cards.sqlite"), os.path.join(D, "sources.sqlite")
_RT = threading.local()
MODEL_NAMES = {"sonnet-5.5": "Claude Sonnet 5.5", "haiku-5.5": "Claude Haiku 5.5", "opus-5.5": "Claude Opus 5.5"}


def _ro(path, key):
    """One read-only connection per thread, reopened when the file is replaced (cards.sqlite is rebuilt with os.replace)."""
    try:
        ino = os.stat(path).st_ino
    except OSError:
        return None
    c = getattr(_RT, key, None)
    if c is None or c[0] != ino:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        if key == "cards":
            con.execute("create virtual table if not exists temp.srcvocab using fts5vocab(main, srcq, row)")
        c = (ino, con); setattr(_RT, key, c)
    return c[1]


def _card_items(xs):
    """Rules, deadlines, penalties as written on the card (never reworded): their article label and their text."""
    out = []
    for x in xs or []:
        if isinstance(x, dict):
            txt = x.get("rule_fr") or x.get("text") or x.get("rule") or ""
            if txt:
                out.append({"article": x.get("article"), "text": txt})
    return out


def card_of(aid):
    c = _ro(CARDS_DB, "cards")
    if c is None:
        return None
    try:
        r = c.execute("select act_id, kind, subjects, summary_ar, summary_fr, applies_to, truncated, model, json from card where act_id=?", (aid,)).fetchone()
    except sqlite3.Error:
        return None
    if not r or not (r[3] or r[4]):
        return None
    try:
        j = json.loads(r[8] or "{}")
    except ValueError:
        j = {}
    eif = j.get("entry_into_force")
    out = {"act_id": r[0], "kind": r[1], "summary": {"ar": r[3], "fr": r[4]}, "applies_to": r[5], "truncated": bool(r[6]),
           "model": r[7], "model_name": MODEL_NAMES.get(r[7], r[7]), "key_rules": _card_items(j.get("key_rules")),
           "deadlines": _card_items(j.get("deadlines")), "penalties": _card_items(j.get("penalties")),
           "entry_into_force": _card_items([eif])[0] if isinstance(eif, dict) and _card_items([eif]) else None}
    try:
        import currency
        lg = _ro(os.path.join(D, "legal_graph.sqlite"), "lg_cur")
        d = (lg.execute("select date from work where act_id=?", (aid,)).fetchone() or [None])[0] if lg is not None else None
        eras = currency.amount_eras(" ".join([r[4] or "", r[3] or "", r[8] or ""]), d)
        out["currency_notes"] = [{"era": e, **{lg_: currency.note(e, lg_) for lg_ in ("fr", "ar", "en")}} for e in eras if e != "UM_NEW"]
    except (sqlite3.Error, ImportError):
        out["currency_notes"] = []
    return out


_SRC_COLS = ("doc_id", "source", "type", "lang", "date", "title", "doc_kind", "summary_ar", "summary_fr", "outcome")


def _src_row(r):
    d_ = dict(zip(_SRC_COLS, r))
    d_["title"] = re.sub(r"\s+", " ", d_["title"] or "").strip()
    return d_


def _src_pages(ids):
    s = _ro(SOURCES_DB, "sources")
    if s is None or not ids:
        return {}
    return {a: (b, c_) for a, b, c_ in s.execute(f"select doc_id, pages, url from doc where doc_id in ({','.join('?' * len(ids))})", list(ids))}


def strong_sources(q, ui=None, k=3):
    """Other official sources (Constitutional Council, Supreme Court, Council of Ministers, constitutions) whose card matches the question
    STRONGLY: at least 3 of the question's words and at least 60% of them in one field of the card (its questions, summary, keywords or
    title), including the question's rarest word and every number it contains. Measured on the 16 citizen questions and 20 questions of
    the independent test set (design/sources_match_check.py): nothing shown there; shown for questions about these sources."""
    c = _ro(CARDS_DB, "cards")
    if c is None:
        return []
    toks = [t for t in dict.fromkeys(tokens(q)) if t not in STOPW and t not in _QSTOP and len(t) > 1]
    if len(toks) < 3:
        return []
    try:
        nrow = c.execute("select count(*) from srcq").fetchone()[0]
        df = {t: (c.execute("select doc from temp.srcvocab where term=?", (t,)).fetchone() or (0,))[0] for t in toks}
        rows = c.execute("select doc_id, toks from srcq where srcq match ? order by bm25(srcq) limit 400", (" OR ".join(f'"{t}"' for t in toks),)).fetchall()
    except sqlite3.Error:
        return []
    rare = max(toks, key=lambda t: (nrow + 1) / (df[t] + 1))
    digits = {t for t in toks if t.isdigit()}
    per = collections.defaultdict(list)
    for d_, tk in rows:
        per[d_].append(set(tk.split()))
    best = {}
    for d_, fields in per.items():
        if digits - set().union(*fields):
            continue
        for ts in fields:
            m = set(toks) & ts
            if len(m) >= 3 and len(m) / len(toks) >= 0.6 and rare in m and len(m) > best.get(d_, 0):
                best[d_] = len(m)
    if not best:
        return []
    ids = sorted(best, key=lambda x: -best[x])[:12]
    cards_ = {r[0]: _src_row(r) for r in c.execute(f"select {', '.join(_SRC_COLS)} from source_card where doc_id in ({','.join('?' * len(ids))})", ids)}
    out, seen = [], set()
    want = "ar" if ui == "ar" else "fr"
    ordered = sorted((cards_[i] for i in ids if i in cards_), key=lambda r: (-best[r["doc_id"]], r["lang"] != want))
    for r in ordered:
        key = (r["source"], r["doc_kind"], r["date"]) if r["date"] else ("id", r["doc_id"])
        if key in seen:
            continue
        seen.add(key); out.append(r)
        if len(out) >= k:
            break
    pg = _src_pages([r["doc_id"] for r in out])
    for r in out:
        r["pages"] = (pg.get(r["doc_id"]) or (None, None))[0]
    return out


ASK_LOCK = threading.Lock()
ACT_LOCK = threading.Lock()


_ID_MASK = re.compile(r"(\bNNI\b|N\.N\.I|numéro national d.identi|n° national d.identi|carte d.identité|\bCNI\b|رقم التعريف الوطني|"
                      r"الرقم الوطني للتعريف|بطاقة التعريف|الرقم الوطني)([\s\S]{0,60}?)(?<![\d.,])\d{9,16}(?![\d.,]\d)", re.I)


def mask_ids(text):
    if not text or not _ID_MASK.search(text):
        return text
    return _ID_MASK.sub(lambda m: m.group(1) + m.group(2) + "[NNI]", text)


@app.get("/api/ask")
def ask(q: str = Query(..., min_length=2, max_length=500), ui: str | None = None,
        on: str | None = Query(None, pattern=r"^\d{4}-\d{2}-\d{2}$"), texts: bool = False):
    """on: statuses on this date instead of the date read in the question; texts: skip the prepared answers. Both are used by the
    exercise's legal adviser (A1-A2, 27 Nov: the scenario date is the clock of every legal check); the site never sends them."""
    on = on if isinstance(on, str) else None
    texts = texts if isinstance(texts, bool) else False
    ui = ui if isinstance(ui, str) else None
    with ASK_LOCK:
        return _ask(q, ui, on, texts)


def _cur_notes(t):
    """Currency notes for a prepared answer that quotes amounts (chat.old_currency_note = the shared DF2 F5 rule; 1 Dec 2026)."""
    import chat as C
    return [n for n in (C.old_currency_note(t),) if n]


def _ask(q, ui=None, on=None, texts=False):
    t, score, close = (None, 0, []) if texts else bank_match(q, near=True)
    if t:
        acts_, when_ = parse_question(t["question"])
        cards_ = [c for tc, n, y in acts_[:3] for (aid,) in L.execute("select act_id from work where type_class=? and number=? and number_year=? order by edition desc", (tc, n, y))
                  for c in [act_card(aid, when_)] if c][:2]
        srcs = [source_info(x) for x in t["sources"]]
        return {"mode": "prepared", "cards": cards_, "question": t["question"], "asked": q, "answer": t["answer"], "cut": bool(t.get("cut")), "sources": srcs,
                "verify": t["verify"], "status_lines": t.get("status_lines", []), "model": t.get("model"), "manual_check": t.get("manual_check"),
                "ts": t.get("ts"), "id": t.get("id"), "match": round(score, 2), "bank": t.get("bank"), "bank_check": BANK_CHECK.get(t.get("bank")),
                "notes": _cur_notes(t)}
    acts, when = parse_question(q)
    when = on or when
    cards, seen_ids = [], set()
    exact = number_acts(q, ui)
    pure = bool(exact) and only_number(q)
    for aid in exact[:4]:
        c = act_card(aid, when)
        if c:
            c["exact"] = True
            c["articles"] = [] if pure else best_articles(aid, q)
            cards.append(c); seen_ids.add(aid)
    for tc, n, y in acts[:3]:
        for (aid,) in L.execute("select act_id from work where type_class=? and number=? and number_year=? order by edition desc", (tc, n, y)):
            if aid in seen_ids:
                continue
            c = act_card(aid, when)
            if c:
                c["articles"] = [] if pure else best_articles(aid, q)
                cards.append(c); seen_ids.add(aid)
    kn, nt = known_words(q)
    nonsense = not cards and (nt == 0 or 2 * kn < nt)
    if not pure and not nonsense:
        signed = (lambda aid: (L.execute("select date from work where act_id=?", (aid,)).fetchone() or [None])[0]) if on else None
        for aid, arts in article_hits(q, 16 if on else 4):
            if aid in seen_ids or len(cards) >= 5:
                continue
            if on and (signed(aid) or "0000") > on:
                continue
            c = act_card(aid, when)
            if c:
                c["articles"] = arts
                cards.append(c); seen_ids.add(aid)
    pages = [] if nonsense else rrf([word_pages(q), word_pages(q, translate=True)])[:6]
    out = []
    for f, p in pages:
        r = G.execute("select text, digits_reliable from page where file=? and page=?", (f, p)).fetchone()
        if r:
            out.append({**page_meta(f, p), "excerpt": best_excerpt(r[0], q), "digits_reliable": bool(r[1])})
    other = [] if nonsense or pure else strong_sources(q, ui)
    return {"mode": "texts", "question": q, "date_asked": when, "acts": cards, "pages": out, "number_only": pure, "near": close,
            "known_words": [kn, nt], "other_sources": other}


@app.get("/api/status/{aid:path}")
def status_on(aid: str, on: str = Query(..., pattern=r"^\d{4}-\d{2}-\d{2}$")):
    """Status of one act on a date (the answer page updates its chip in place)."""
    st = legal_graph.status_at(L, aid, on)
    return {"act_id": aid, "on": on, "status": st["status"], "evidence": st["evidence"][:4]}


@app.get("/api/suggest")
def suggest(by: str | None = None):
    pick = {"fr": [], "ar": []}
    good = [t for _, _k, t in BANKQ if t["verify"]["ok"] and not t.get("refused") and t.get("category") not in ("ige-eval", "refus-attendu")]
    if by == "subject":
        out = {}
        for t in good:
            cat = "institutions" if t.get("category") == "date-en-vigueur" else t.get("category")
            L_ = out.setdefault(cat, {"fr": [], "ar": []}).get(t.get("lang"))
            if L_ is not None and len(L_) < 4 and len(t["question"]) < 120 and t["question"] not in L_:
                L_.append(t["question"])
        return out
    for t in good:
        L_ = pick.get(t.get("lang"))
        if L_ is not None and len(L_) < 6 and len(t["question"]) < 110:
            L_.append(t["question"])
    return pick


ACT_TYPES = ("loi", "ordonnance", "décret", "arrêté", "décision", "circulaire", "délibération")
WORK_COLS = ("act_id", "edition", "type_class", "number", "number_year", "date", "title", "file", "page", "issue")


def _work_row(r):
    d_ = dict(zip(("act_id", "edition", "type", "number", "year", "date", "title", "file", "page", "issue"), r)); d_["title"] = clean_title(d_["title"])
    d_["pub_date"] = ISSUE.get(d_["file"], (None, None, None))[2]
    return d_


@app.get("/api/acts")
def acts_search(response: Response, q: str | None = Query(None, max_length=200), type: str | None = None, sector: str | None = Query(None, max_length=80),
                edition: str | None = None, year_from: int | None = Query(None, alias="from", ge=1900, le=2100),
                year_to: int | None = Query(None, alias="to", ge=1900, le=2100), sort: str = "rel", offset: int = Query(0, ge=0, le=100000),
                limit: int = Query(30, ge=1, le=60), ui: str | None = None):
    """Find texts. With q only (the v1 call) the answer is unchanged: up to 30 texts, best first.
    Filters (all optional, read-only SQL with bound parameters): type, sector (as classified in the act index), edition, from/to (year of
    the text), sort = rel | new | old, offset/limit. The total number of matches is in the X-Total-Count header."""
    q = (q or "").strip()
    where, args = [], []
    if type in ACT_TYPES:
        where.append("w.type_class=?"); args.append(type)
    if edition in ("ar", "fr"):
        where.append("w.edition=?"); args.append(edition)
    if year_from:
        where.append("substr(w.date,1,4) >= ?"); args.append(f"{year_from:04d}")
    if year_to:
        where.append("substr(w.date,1,4) <= ?"); args.append(f"{year_to:04d}")
    if sector:
        where.append("w.act_id in (select act_id from act where sector=?)"); args.append(sector)
    if len(q) < 2:
        if not where:
            response.headers["X-Total-Count"] = "0"
            return []
        cond = " and ".join(where)
        AT = f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro"
        con = live_articles(sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True))
        try:
            con.execute("attach database ? as x", (AT,)); cond = cond.replace("from act where", "from x.act where")
            total = con.execute(f"select count(*) from work w where {cond}", args).fetchone()[0]
            order = "w.date asc" if sort == "old" else "w.date desc"
            rows = con.execute(f"select {', '.join('w.' + c for c in WORK_COLS)} from work w where {cond} "
                               f"order by (w.date is null), {order} limit ? offset ?", args + [limit, offset]).fetchall()
        finally:
            con.close()
        response.headers["X-Total-Count"] = str(total)
        return [_work_row(r) for r in rows]
    acts, _ = parse_question(q)
    exact = number_acts(q, ui)
    res = list(exact)
    for tc, n, y in acts[:3]:
        res += [r[0] for r in L.execute("select act_id from work where type_class=? and number=? and number_year=?", (tc, n, y))]
    words = [w for w in re.findall(r"[\w؀-ۿ]{3,}", q.lower()) if w not in STOPW][:12]
    fts = []
    if words:
        fts = [r[0] for r in A.execute("select act_id from act_fts where act_fts match ? order by bm25(act_fts) limit 20000",
                                       (" AND ".join(f'"{w}"' for w in words),))]
        if sort == "rel" and fts:
            phrase = fold(q)
            def boost(i_aid):
                i, aid = i_aid
                w = L.execute("select type_class, title, number_year from work where act_id=?", (aid,)).fetchone()
                if not w:
                    return (9, i)
                ft = fold(clean_title(w[1] or ""))
                b = (0 if phrase and phrase in ft else 2) + (0 if re.match(r"(portant |relative? (a|au) )?(code|statut general)", ft) else 1) \
                    + {"loi": 0, "ordonnance": 0, "décret": 1}.get(w[0], 2) + (0 if w[2] else 2)
                return (b, i)
            top = sorted(enumerate(fts[:200]), key=boost)
            fts = [aid for _, aid in top] + fts[200:]
    res += fts
    seen, out = set(), []
    ex = set(exact)
    for aid in res:
        if aid in seen:
            continue
        seen.add(aid)
        w = L.execute(f"select {', '.join(WORK_COLS)} from work where act_id=?", (aid,)).fetchone()
        if not w:
            continue
        d_ = _work_row(w)
        if aid in ex:
            d_["exact"] = True
        if type in ACT_TYPES and d_["type"] != type or edition in ("ar", "fr") and d_["edition"] != edition:
            continue
        yr_ = int(d_["date"][:4]) if d_["date"] and d_["date"][:4].isdigit() else None
        if (year_from and (not yr_ or yr_ < year_from)) or (year_to and (not yr_ or yr_ > year_to)):
            continue
        if sector and (A.execute("select sector from act where act_id=?", (aid,)).fetchone() or [None])[0] != sector:
            continue
        out.append(d_)
    if sort in ("new", "old"):
        dated = sorted((d_ for d_ in out if d_["date"]), key=lambda d_: d_["date"], reverse=sort == "new")
        out = dated + [d_ for d_ in out if not d_["date"]]
    response.headers["X-Total-Count"] = str(len(out))
    return out[offset:offset + limit]


@app.get("/api/acts/facets")
@functools.lru_cache(1)
def acts_facets():
    """Counts used by the Texts page: texts per type and per sector (as classified in the act index)."""
    types = dict(L.execute("select type_class, count(*) from work group by type_class").fetchall())
    sectors = dict(A.execute("select sector, count(*) from act where sector is not null group by sector").fetchall())
    return {"types": types, "sectors": sectors}


def _date_conflicts():
    """findings/two-date-signatures-*.json: {act_id: {"fr": {date, file, page, printed}, "ar": {...}}} for both editions of each law."""
    out = {}
    for fp in sorted(glob.glob(os.path.join(FIND, "two-date-signatures-*.json"))):
        for it in json.load(open(fp)).get("items", []):
            for aid in it.get("act_ids", []):
                out[aid] = {ed: {k: it[ed].get(k) for k in ("date", "file", "page", "printed", "checked_on")} for ed in ("fr", "ar")}
    return out


DATE_CONFLICT = _date_conflicts()


def merged_into(aid):
    """The real act for an id merged away (D15), checked on every call (R4 review: a flag read at start-up missed a table created later)."""
    try:
        m = L.execute("select act_id from act_merged where dup_id=?", (aid,)).fetchone()
    except sqlite3.OperationalError:
        return None
    return m[0] if m else None


@app.get("/api/act/{aid:path}")
def act(aid: str, on: str | None = None, q: str | None = None):
    with ACT_LOCK:
        c = _act(merged_into(aid) or aid, on)
        if isinstance(q, str) and q.strip():
            c["q_rank"] = _rank_in_act(c["act_id"], q[:480])
    return c


def _rank_in_act(aid, q, k=8):
    from article_search import dense_sim
    rows = L.execute("select rowid, art_no, text from article where act_id=? order by rowid", (aid,)).fetchall()
    if not rows:
        return []
    sims = dense_sim(q, [r[0] for r in rows])
    qt = set(t for t in tokens(q) if t not in STOPW)
    word = sorted(rows, key=lambda r: -len(qt & set(tokens(r[2] or ""))))
    mean = sorted([r for r in rows if r[0] in sims], key=lambda r: -sims[r[0]])
    f = {}
    for i, r in enumerate(word[:40]):
        f[r[0]] = f.get(r[0], 0) + 1 / (60 + i)
    for i, r in enumerate(mean[:40]):
        f[r[0]] = f.get(r[0], 0) + 1.5 / (60 + i)
    no = {r[0]: r[1] for r in rows}
    return [{"no": no[rid], "score": round(f[rid], 5), "sim": round(sims.get(rid, 0.0), 4)} for rid in sorted(f, key=lambda x: -f[x])[:k]]


def _act(aid, on=None):
    c = act_card(aid, on)
    if not c:
        raise HTTPException(404, "unknown act")
    life, other = events_of(aid)
    arts = L.execute("select art_no, label, page, text from article where act_id=? order by rowid", (aid,)).fetchall()
    c["articles"] = [{"no": a[0], "label": a[1], "page": a[2], "text": mask_ids(a[3][:4000])} for a in arts[:1500]]
    c["life"], c["homonym_events"] = life, other[:10]
    nid = CANON.get(aid, aid)
    n = GR.execute("select cited_by, cites, amended_by, repealed, pagerank from node where node_id=?", (nid,)).fetchone()
    c["graph"] = dict(zip(("cited_by", "cites", "amended_by", "repealed", "pagerank"), n)) if n else None

    def nb(sql, args):
        res = []
        for other_id, kind, proof, f, p in GR.execute(sql, args):
            w = GR.execute("select type_class, number, number_year, date, title from node where node_id=?", (other_id,)).fetchone()
            if w:
                res.append({"act_id": other_id, "kind": kind, "type": w[0], "number": w[1], "year": w[2], "date": w[3], "title": clean_title(w[4] or "")[:140],
                            "proof": (proof or "")[:260], "file": f, "page": p})
        return res
    c["based_on"] = nb("select dst, kind, proof, file, page from edge where src=? and resolved=1 and kind in ('cites','refers') limit 40", (nid,))
    c["cited_by"] = nb("select src, kind, proof, file, page from edge where dst=? and resolved=1 and kind in ('cites','refers') order by rowid desc limit 40", (nid,))
    if c["act_id"] in DATE_CONFLICT:
        c["date_conflict"] = DATE_CONFLICT[c["act_id"]]
    return c


@app.get("/api/page/{f}/{p}")
def page(f: str, p: int):
    r = G.execute("select text, text_source, digits_reliable, quality_flags from page where file=? and page=?", (f, p)).fetchone()
    n = G.execute("select count(*) from page where file=?", (f,)).fetchone()[0]
    if not r:
        return JSONResponse({"error": "unknown page" if n else "unknown file", "pages": n, **(page_meta(f, 1) if n else {})}, status_code=404)
    tw = A.execute("select ar_file, ar_page from page_twin where fr_file=? and fr_page=? union select fr_file, fr_page from page_twin where ar_file=? and ar_page=?", (f, p, f, p)).fetchall()
    acts = [dict(zip(("act_id", "type", "number", "year", "date", "title"), x)) for x in
            L.execute("select act_id, type_class, number, number_year, date, title from work where file=? and page=?", (f, p))]
    return {**page_meta(f, p), "pages": n, "text": mask_ids(r[0]), "text_source": r[1], "digits_reliable": bool(r[2]), "flags": r[3],
            "twins": [{"file": a, "page": b} for a, b in tw], "acts": acts}


@app.get("/api/img/{f}/{p}.webp")
def img(f: str, p: int, w: int = 1000):
    w = 480 if w <= 480 else 1000 if w <= 1000 else 1800
    if f not in PDF:
        raise HTTPException(404, "unknown file")
    out = os.path.join(CACHE, f"{f}_{p}_{w}.webp")
    if not os.path.exists(out):
        from PIL import Image
        dpi = 72 if w == 480 else 130 if w == 1000 else 220
        raw = subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-png", "-f", str(p), "-l", str(p), PDF[f]], capture_output=True, timeout=60).stdout
        if not raw:
            raise HTTPException(404, "page not rendered")
        im = Image.open(io.BytesIO(raw))
        if im.size[0] > im.size[1] * 1.1:
            try:
                big = raw if dpi >= 130 else subprocess.run(["pdftoppm", "-r", "130", "-gray", "-png", "-f", str(p), "-l", str(p), PDF[f]],
                                                            capture_output=True, timeout=60).stdout
                osd = subprocess.run(["tesseract", "-", "-", "--psm", "0"], input=big, capture_output=True, timeout=30).stdout.decode()
                rot = int(re.search(r"Rotate: (\d+)", osd).group(1)); conf = float(re.search(r"Orientation confidence: ([\d.]+)", osd).group(1))
                if rot and conf >= 2:
                    im = im.rotate(-rot, expand=True)
            except Exception:
                pass
        if im.size[0] > w:
            im = im.resize((w, round(im.size[1] * w / im.size[0])), Image.LANCZOS)
        im.save(out + ".tmp", "WEBP", quality=72, method=4); os.replace(out + ".tmp", out)
    return FileResponse(out, media_type="image/webp", headers={"Cache-Control": "public, max-age=604800"})


_FIND = {}


HELD = []


def _findings():
    """Confirmed findings, re-read when verified.jsonl changes (new kinds arrive while the app runs: no restart needed)."""
    fp = os.path.join(FIND, "verified.jsonl")
    m = tuple(os.stat(x).st_mtime if os.path.exists(x) else 0 for x in (fp, os.path.join(FIND, "recheck-3.jsonl"), os.path.join(WEB, "data", "finding-crops", "index.json")))
    if _FIND.get("m") != m:
        _FIND["v"], _FIND["m"] = _read_findings(fp), m
    return _FIND["v"]


def _recheck():
    """27 Nov (owner: every claim verified 2-3 times): readings 2 and 3 of each finding (findings/recheck-3.jsonl) and the proof crops."""
    rc, crops = {}, {}
    p = os.path.join(FIND, "recheck-3.jsonl")
    if os.path.exists(p):
        for l in open(p):
            if l.strip():
                r = json.loads(l); rc[r["key"]] = r
    cp = os.path.join(WEB, "data", "finding-crops", "index.json")
    if os.path.exists(cp):
        crops = json.load(open(cp))
    return rc, crops


def _read_findings(fp):
    out = []
    rc, crops = _recheck()
    HELD.clear()
    for l in open(fp):
        if not l.strip():
            continue
        r = json.loads(l)
        if r.get("status") != "CONFIRMED":
            continue
        x = rc.get(r["key"])
        if (x and x["verdict"] != "CONFIRMED_3") or r.get("kind") == "unsure" or (rc and not x and (r.get("fr") or r.get("ar") or r.get("page"))):
            HELD.append({"key": r["key"], "why": "unsure classification" if r.get("kind") == "unsure" else
                         ("readings disagree" if x else "not yet re-read")})
            continue
        if x:
            r["readings"] = {"n": 3, "readers": ["A: " + str(r.get("verifier") or "")[:60], "B: Claude Sonnet 5.5 (Bedrock)", "C: Claude Opus 5.5 (Bedrock)"],
                             "ts": x.get("ts")}
            r["crops"] = {ed: {"img": c["img"]} for ed, c in (crops.get(r["key"]) or {}).items() if c.get("img")}
        out.append({k: r.get(k) for k in ("key", "check", "subject", "finding", "kind", "pattern")} | {"fr": r.get("fr"), "ar": r.get("ar"), "verifier": r.get("verifier"), "ts": r.get("ts"),
                                                                                            "page": r.get("page"), "other_edition": r.get("other_edition"),
                                                                                            "readings": r.get("readings"), "crops": r.get("crops")})
    return out


@app.get("/api/findings")
def findings():
    return _findings()


@app.get("/api/findings/held")
def findings_held():
    """Findings kept out of the public list until their readings agree (transparency: how many, and why)."""
    _findings()
    return {"n": len(HELD), "items": HELD}


@app.get("/api/issues/landmarks")
def issue_landmarks():
    return LANDMARKS


@app.get("/api/card/{aid:path}")
def card(aid: str):
    """The knowledge card of one act (written by an AI model from the act's text), or {"card": null} when the act has none."""
    return {"card": card_of(aid)}


@app.get("/api/bank/check")
def bank_check():
    """What the independent judge found on a sample of each bulk set of prepared answers (counted from its verdict file)."""
    return BANK_CHECK


@app.get("/api/sources/facets")
def sources_facets():
    """Other official sources: documents with a card, by source and kind; how many documents were collected in all."""
    c, s = _ro(CARDS_DB, "cards"), _ro(SOURCES_DB, "sources")
    if c is None:
        raise HTTPException(503, "cards not available")
    by = [{"source": a, "kind": b, "n": n} for a, b, n in c.execute("select source, doc_kind, count(*) from source_card group by 1, 2 order by 1, 3 desc")]
    return {"by": by, "carded": sum(x["n"] for x in by), "collected": s.execute("select count(*) from doc").fetchone()[0] if s else None}


@app.get("/api/sources")
def sources_list(response: Response, source: str | None = Query(None, max_length=80), kind: str | None = Query(None, max_length=60),
                 q: str | None = Query(None, max_length=200), offset: int = Query(0, ge=0, le=10000), limit: int = Query(20, ge=1, le=60)):
    c = _ro(CARDS_DB, "cards")
    if c is None:
        raise HTTPException(503, "cards not available")
    where, args = [], []
    if source:
        where.append("source=?"); args.append(source)
    if kind:
        where.append("doc_kind=?"); args.append(kind)
    if q and len(q.strip()) >= 2:
        toks = [t for t in dict.fromkeys(tokens(q)) if t not in STOPW and len(t) > 1][:12]
        if toks:
            try:
                ids = [r[0] for r in c.execute("select distinct doc_id from srcq where srcq match ?", (" AND ".join(f'"{t}"' for t in toks),))]
            except sqlite3.Error:
                ids = []
            where.append(f"doc_id in ({','.join('?' * len(ids)) or 'null'})"); args += ids
    cond = (" where " + " and ".join(where)) if where else ""
    total = c.execute(f"select count(*) from source_card{cond}", args).fetchone()[0]
    rows = [_src_row(r) for r in c.execute(f"select {', '.join(_SRC_COLS)} from source_card{cond} order by coalesce(nullif(date, ''), '0000') desc, doc_id desc limit ? offset ?", args + [limit, offset])]
    pg = _src_pages([r["doc_id"] for r in rows])
    for r in rows:
        r["pages"] = (pg.get(r["doc_id"]) or (None, None))[0]
    response.headers["X-Total-Count"] = str(total)
    return rows


@app.get("/api/source/{doc_id}")
def source_doc(doc_id: int):
    c, s = _ro(CARDS_DB, "cards"), _ro(SOURCES_DB, "sources")
    if c is None or s is None:
        raise HTTPException(503, "sources not available")
    r = c.execute(f"select {', '.join(_SRC_COLS)}, json from source_card where doc_id=?", (doc_id,)).fetchone()
    d_ = s.execute("select pages, url, searchable_pages from doc where doc_id=?", (doc_id,)).fetchone()
    if not r or not d_:
        raise HTTPException(404, "unknown document")
    out = _src_row(r[:-1])
    try:
        j = json.loads(r[-1] or "{}")
    except ValueError:
        j = {}
    out.update(pages=d_[0], url=d_[1], key_points=[x for x in (j.get("key_points") or []) if isinstance(x, (str, dict))][:12], number=j.get("number"),
               truncated=bool(j.get("truncated")), text_pages=[p for (p,) in s.execute("select page from page where doc_id=? and length(trim(coalesce(text,''))) > 0 order by page", (doc_id,))])
    return out


@app.get("/api/source/{doc_id}/page/{p}")
def source_page(doc_id: int, p: int):
    s = _ro(SOURCES_DB, "sources")
    if s is None:
        raise HTTPException(503, "sources not available")
    n = (s.execute("select pages from doc where doc_id=?", (doc_id,)).fetchone() or (None,))[0]
    r = s.execute("select text, text_source from page where doc_id=? and page=?", (doc_id, p)).fetchone()
    if not r:
        return JSONResponse({"error": "unknown page" if n else "unknown document", "pages": n}, status_code=404)
    return {"doc_id": doc_id, "page": p, "pages": n, "text": mask_ids(r[0] or ""), "text_source": r[1]}


@app.post("/api/chat/feedback")
def chat_feedback(payload: dict = Body(...)):
    """Useful / not useful on a chat answer: one line in data/chat-feedback.jsonl on this machine, never sent anywhere.
    The question is masked again (ID numbers, phones, e-mails) before it is written."""
    vote = payload.get("vote")
    if vote not in ("up", "down"):
        raise HTTPException(400, "vote must be up or down")
    try:
        from chat import scrub
    except Exception:
        def scrub(x):
            return "", 0
    fp = os.path.join(os.path.dirname(WEB), "data", "chat-feedback.jsonl")
    os.makedirs(os.path.dirname(fp), exist_ok=True)
    with open(fp, "a") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "vote": vote, "ui": payload.get("ui"), "mode": payload.get("mode"),
                            "asked": scrub(str(payload.get("asked") or "")[:800])[0], "understood": scrub(str(payload.get("understood") or "")[:800])[0]},
                           ensure_ascii=False) + "\n")
    return {"ok": True}


@app.get("/api/stats")
def stats():
    fp = os.path.join(WEB, "data", "stats.json")
    if not os.path.exists(fp):
        raise HTTPException(503, "stats not built: run server/build_stats.py")
    return FileResponse(fp, media_type="application/json")


@app.get("/")
def index():
    return FileResponse(os.path.join(WEB, "index.html"), headers={"Cache-Control": "no-cache"})


from chat_api import make_router as _chat_router
app.include_router(_chat_router(PIPE, bank_match, source_info, ASK_LOCK,
                                lambda t: keep_cited(t.get("status_lines") or [], t.get("answer") or "", t.get("sources"), L)[0]))
from categories_api import make_router as _categories_router
app.include_router(_categories_router(D))
try:
    from exercise.api import make_router as _exercise_router
    _port = sys.argv[sys.argv.index("--port") + 1] if "--port" in sys.argv[:-1] else os.environ.get("SANAD_PORT", "8765")
    app.include_router(_exercise_router(os.environ.get("SANAD_URL") or f"http://127.0.0.1:{_port}"))
except ImportError as _e:
    print(f"exercise API not mounted: {_e}", flush=True)
app.mount("/", StaticFiles(directory=WEB), name="web")

if __name__ == "__main__":
    import uvicorn
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8765); ap.add_argument("--host", default="127.0.0.1")
    a = ap.parse_args()
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")
