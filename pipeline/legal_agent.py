"""Legal adviser over the WHOLE Journal officiel of Mauritania (1959-2026, FR + AR) + the IGE knowledge base.
Pipeline (each step is logged in the returned trace):
 1. retrieve   - IGE knowledge base (ask.retrieve: act cards, timeline, in-force-by-date, entity files)
               - Gazette pages: normalised word search (search-norm.sqlite) in the question's language, the same words translated
                 FR<->AR with the lexicon mined from linked act titles, and Cohere v4 vectors when AWS is available
               - fused by reciprocal rank fusion; best passages of the best pages
 2. status     - for every act found in the context (acts.sqlite), the later acts whose TITLE says they amend / complete /
                 repeal it ("STATUT" lines) -> the answer can warn that a text was changed
 3. answer     - Claude Sonnet 5.5 (Bedrock EU), only from the numbered extracts, with citations [n]
 4. verify     - deterministic check: every number of >= 3 digits and every act number in the answer must appear in the cited
                 extracts; anything else is listed as UNSUPPORTED (never silently accepted)
Usage: ./sanad-run uv run -q --with boto3 --with numpy --with snowballstemmer python legal_agent.py "question" [--no-dense] [--json]
"""
import argparse, collections, json, os, re, sqlite3, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ask, llm
from textnorm import tokens
from act_index import REF, REF_CLASS, split_num, parse_date as _pd
import legal_graph
from live_view import live_articles
import currency

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
STOPW = set(tokens("le la les de des du un une et en au aux pour par sur dans est sont quel quelle quels quelles qui que quoi dont où "
                   "comment ce cette ces il elle ils elles ou ne pas plus mauritanie république في من على إلى الى عن ما ماذا هل التي الذي "
                   "هي هو هذه هذا ذلك تلك كيف متى أين أو ثم كان كانت قد لا لم لن"))
SYSTEM = ask.SYSTEM.replace("Tu es l'assistant juridique de l'Inspection Générale d'État (IGE) de Mauritanie.",
                            "Tu es l'assistant juridique de l'Inspection Générale d'État (IGE) de Mauritanie, avec accès au Journal officiel complet (1959-2026).") + """
- Les extraits « JO » sont des pages du Journal officiel : cite le numéro du JO, l'édition (FR/AR) et la page PDF.
- Les lignes « STATUT » viennent de l'index des actes : un texte plus récent dit modifier, compléter ou abroger l'acte cité.
  Signale-le (« modifié par … ») et ne présente pas comme seul applicable un texte que l'on sait modifié ou abrogé.
- Les lignes « STATUT À LA DATE » viennent du moteur de statut juridique (abrogations et modifications vérifiées, citation exacte
  de l'acte abrogeant). Elles priment pour dire si un texte était en vigueur à une date. « PRÉSUMÉ EN VIGUEUR » veut dire qu'aucune
  abrogation n'a été trouvée dans l'index, pas une certitude : dis-le. « ABROGÉ EN PARTIE » : seules les dispositions contraires le sont.
- Un extrait marqué « chiffres à vérifier » vient d'une ancienne OCR : donne le chiffre mais dis qu'il faut le vérifier sur l'image.
- Quand l'en-tête d'un extrait JO indique « textes imprimés sur cette page », plusieurs textes se suivent sur la page : avant
  d'attribuer un article à un texte, vérifie à quel texte il appartient (numéros d'articles indiqués). Sur ces pages, chaque
  article est précédé du texte auquel il appartient, entre ⟦ ⟧ : n'attribue jamais un article à un autre texte que celui indiqué."""


_LGP = {}
ACT_ART = os.environ.get("SANAD_ACT_ART", "words")
ACT_ART_N = int(os.environ.get("SANAD_ACT_ART_N", "4"))
ACT_CHARS = int(os.environ.get("SANAD_ACT_CHARS", "3200"))
ART_ACTS = int(os.environ.get("SANAD_ART_ACTS", "5"))
PASSAGE_PREV = os.environ.get("SANAD_PASSAGE_PREV", "1") == "1"
DENSE_BLOCK = int(os.environ.get("SANAD_DENSE_BLOCK", "4"))


def legal_graph_page(rid):
    """(file, page) of an article rowid in legal_graph.sqlite."""
    if "c" not in _LGP:
        _LGP["c"] = live_articles(sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True, check_same_thread=False))
    r = _LGP["c"].execute("select w.file, a.page from article a join work w using(act_id) where a.rowid=?", (rid,)).fetchone()
    return (r[0], r[1]) if r and r[0] and r[1] is not None else None


class Gazette:
    def __init__(self, dense=True):
        self.n = sqlite3.connect(f"file:{os.path.join(D, 'search-norm.sqlite')}?mode=ro", uri=True, check_same_thread=False)
        self.p = sqlite3.connect(f"file:{os.path.join(D, 'passages.sqlite')}?mode=ro", uri=True, check_same_thread=False)
        self.a = sqlite3.connect(f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro", uri=True, check_same_thread=False)
        L = json.load(open(os.path.join(D, "lexicon-fr-ar.json"))); self.lex = {**L["fr2ar"], **L["ar2fr"]}
        self.V = np.load(os.path.join(D, "vectors-int8.npy"), mmap_mode="r") if dense and os.path.exists(os.path.join(D, "vectors-int8.npy")) else None
        if self.V is not None:
            nf = os.path.join(D, "vectors-int8.norms.npy")
            if not os.path.exists(nf):
                np.save(nf, np.concatenate([np.linalg.norm(self.V[i:i + 50000].astype(np.float32), axis=1) for i in range(0, len(self.V), 50000)]))
            self.norms = np.load(nf) + 1e-6

    def words(self, q, translate=False, n=60):
        toks = [t for t in dict.fromkeys(tokens(q)) if t not in STOPW and len(t) > 1]
        if translate:
            toks = list(dict.fromkeys(a for t in toks for a, d in self.lex.get(t, [])[:2] if d >= 0.3))
        if not toks:
            return []
        fts = " OR ".join(f'"{t}"' for t in toks[:50])
        return [(f, p) for f, p in self.n.execute("select file, page from pages_norm where pages_norm match ? order by bm25(pages_norm) limit ?", (fts, n))]

    def dense(self, q, n=60):
        if os.environ.get("SANAD_PAGE_DENSE", "bge") == "bge":
            return self.dense_bge(q, n)
        if self.V is None:
            return []
        r = ask.client().invoke_model(modelId="eu.cohere.embed-v4:0", contentType="application/json", accept="application/json",
                                      body=json.dumps({"texts": [q], "input_type": "search_query", "embedding_types": ["float"], "output_dimension": 1024}))
        qv = np.array(json.loads(r["body"].read())["embeddings"]["float"][0], dtype=np.float32)
        s = np.empty(len(self.V), dtype=np.float32)
        for i in range(0, len(self.V), 50000):
            s[i:i + 50000] = self.V[i:i + 50000].astype(np.float32) @ qv / self.norms[i:i + 50000]
        top = np.argpartition(-s, 400)[:400]; top = top[np.argsort(-s[top])]
        out = []
        for i in top:
            f, p = self.p.execute("select file, page from passage where id=?", (int(i) + 1 - 1,)).fetchone()
            if (f, p) not in out:
                out.append((f, p))
            if len(out) >= n:
                break
        return out

    def dense_bge(self, q, n=60):
        """Pages of the articles closest in meaning to the question (BGE-M3 article vectors, ONNX on CPU, no cloud call)."""
        import article_search
        if not article_search.DENSE:
            return []
        out = []
        for rid in article_search.dense_rids(q, k=300):
            r = legal_graph_page(rid)
            if r and r not in out:
                out.append(r)
            if len(out) >= n:
                break
        return out

    def best_passage(self, f, p, q):
        rows = self.p.execute("select text, text_source, digits_reliable from passage where file=? and page=? order by part", (f, p)).fetchall()
        if not rows:
            return None
        qt = set(t for t in tokens(q) if t not in STOPW)
        i = max(range(len(rows)), key=lambda j: len(qt & set(tokens(rows[j][0]))))
        best = rows[i]
        if PASSAGE_PREV and i > 0:
            prv = rows[i - 1][0]
            best = (prv[-800:] + "\n" + best[0], best[1], best[2] and rows[i - 1][2])
        if i + 1 < len(rows):
            nxt = rows[i + 1][0]
            nxt = nxt.split("\n", 1)[1] if nxt.startswith("[Journal") and "\n" in nxt else nxt
            best = (best[0] + "\n" + nxt[:1000], best[1], best[2] and rows[i + 1][2])
        return best

    def status(self, f, p):
        """Acts starting on this page, and later acts whose title says they amend/complete/repeal them."""
        out = []
        for aid, tc, num, yr, date, title in self.a.execute("select act_id, type_class, number, number_year, date, title from act where file=? and page=?", (f, p)):
            if getattr(self, "_lg", None) is None:
                self._lg = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True, check_same_thread=False)
            for kind, sid, sdate, stitle, sf, sp in self.a.execute(
                    "select r.kind, r.act_id, a.date, a.title, a.file, a.page from relation r join act a on a.act_id=r.act_id "
                    "where r.target_class=? and r.target_number=? and r.target_year=? and a.act_id!=? "
                    "and (a.date is null or ? is null or a.date > ?) limit 5", (tc, num, yr, aid, date, date)):
                if not legal_graph.event_applies_to(self._lg, aid, sid):
                    continue
                part = kind == "repeals" and bool(PARTIAL_T.search(stitle or ""))
                verb = ("voit certaines de ses dispositions abrogées ou remplacées" if part else
                        "est abrogé" if kind == "repeals" else "est modifié" if kind == "amends" else "est complété")
                at = "@" + aid.split("@", 1)[1] if "@" in aid else ""
                out.append(f"STATUT: {tc} {num}-{yr}{at} ({date or 'date ?'}) {verb} "
                           f"par {sid.split(':', 1)[1]} du {sdate or '?'} « {stitle[:120]} » (JO {sf} p.{sp})")
        return out


CUR = re.compile(r"ouguiya|\bUM\b|\bMRU\b|N-UM|A-UM|أوقية|اوقية|أوقيه|" + currency.CFA.pattern, re.I)
PARTIAL_T = re.compile(r"certain|partiel|quelques|dispositions de l.article|l.article|les articles|بعض|المادة|المواد|جزئي", re.I)
QREF = re.compile(r"(loi organique|loi|ordonnance|d[ée]cret|arr[êe]t[ée]|d[ée]cision|القانون النظامي|القانون|الأمر القانوني|المرسوم|المقرر|القرار)\s*"
                  r"(?:n\s*[°º]|n°|no|رقم)?\s*([0-9]{1,5}\s*[-–/.]\s*[0-9]{2,4})", re.I)
QDATE = re.compile(r"\d{1,2}\s*(?:er)?\s+[^\d\s]{3,}\s+\d{4}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4}")
QYEAR = re.compile(r"(?<!\w)(?:en|année|سنة|عام|في سنة)\s+((?:19|20)\d{2})(?!\d)", re.I)
CLS = {"loi organique": "loi", "loi": "loi", "ordonnance": "ordonnance", "décret": "décret", "decret": "décret", "arrêté": "arrêté", "arrete": "arrêté",
       "décision": "décision", "decision": "décision", "القانون النظامي": "loi", "القانون": "loi", "الأمر القانوني": "ordonnance", "المرسوم": "décret",
       "المقرر": "arrêté", "القرار": "décision"}


def parse_question(q):
    """Acts named in the question (type class, number, year) and the date the question is about (ISO), if any."""
    t = q.translate(DIG); acts = []
    for m in QREF.finditer(t):
        n, y, _ = split_num(m.group(2), None)
        parts = [x for x in re.split(r"\s*[-–/.]\s*", m.group(2).strip()) if x]
        if y is None and len(parts) == 2:
            a_, b_ = parts
            if len(a_) == 2: y, n = ("19" if int(a_) > 40 else "20") + a_, b_.lstrip("0") or "0"
            elif len(b_) == 2: y, n = ("19" if int(b_) > 40 else "20") + b_, a_.lstrip("0") or "0"
        if y:
            acts.append((CLS.get(m.group(1).lower().replace("é", "é"), m.group(1).lower()), n, y))
    dates = [d for d in (_pd(x, "fr") or _pd(x, "ar") for x in QDATE.findall(t)) if d]
    when = dates[-1] if len(dates) >= 2 or (dates and not acts) else None
    if not when:
        y = QYEAR.search(t)
        when = f"{y.group(1)}-12-31" if y else None
    return acts, when


def act_dates(q):
    """{(type, number, year): date} for acts named in the question WITH their date ("décret n° 057-2015 du 24 mars 2015")."""
    t = q.translate(DIG); out = {}
    for m in QREF.finditer(t):
        tail = t[m.end():m.end() + 45]
        dm = re.match(r"\s*(?:du|en date du|الصادر بتاريخ|الصادر في|المؤرخ في|بتاريخ)\s*(" + QDATE.pattern + ")", tail)
        if not dm:
            continue
        d = _pd(dm.group(1), "fr") or _pd(dm.group(1), "ar")
        for a in parse_question(t[m.start():m.end()])[0]:
            if d:
                out[a] = d
    return out


def rrf(lists, k=60, w=None):
    sc = collections.defaultdict(float)
    for j, L in enumerate(lists):
        for r, x in enumerate(L):
            sc[x] += (w[j] if w else 1) / (k + r)
    return [x for x, _ in sorted(sc.items(), key=lambda z: -z[1])]


_LG = None


def texts_on_page(f, p):
    """When a page carries SEVERAL texts, which articles belong to which ("loi 31-2015 : art. 20-26 ; loi 32-2015 : art. 1-31").
    Two v3 answers (399, 438) gave art. 31 of the legal-aid law, printed on the same page, to the anti-slavery law (24 Nov)."""
    global _LG
    if _LG is None:
        _LG = live_articles(sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True, check_same_thread=False))
    rows = _LG.execute("select w.type_class, w.number, w.number_year, min(a.art_no), max(a.art_no), min(a.rowid) from article a "
                       "join work w using(act_id) where w.file=? and a.page=? group by a.act_id order by min(a.rowid)", (f, p)).fetchall()
    if len(rows) < 2:
        return ""
    return " ; ".join(f"{tc} {n}-{y} : art. {lo}" + (f"-{hi}" if hi != lo else "") for tc, n, y, lo, hi, _ in rows)


def label_articles(f, p, text):
    """On a page with SEVERAL texts, put the owner act before each article of the passage ("⟦loi 30-2015⟧ Article 31 : …").
    The header line alone did not stop the model from giving art. 31 of the legal-aid law to the anti-slavery law (v3d 399, 438)."""
    global _LG
    if _LG is None:
        texts_on_page(f, p)
    rows = _LG.execute("select w.type_class, w.number, w.number_year, a.text from article a join work w using(act_id) "
                       "where w.file=? and a.page=? order by a.rowid", (f, p)).fetchall()
    if len({(r[0], r[1], r[2]) for r in rows}) < 2:
        return text
    for tc, n, y, atext in rows:
        words = re.findall(r"\S+", atext or "")[:6]
        if len(words) < 3:
            continue
        m = re.search(r"\s+".join(re.escape(w) for w in words), text)
        if m and not text[max(0, m.start() - 2):m.start()].endswith("⟧ "):
            text = text[:m.start()] + f"⟦{tc} {n}-{y}⟧ " + text[m.start():]
    return text


XLANG_SYS = """Translate the user's question about Mauritanian law into {lang}, as a jurist would phrase it in the Official Gazette's
{lang} edition (official legal vocabulary). Keep every number, date and act number exactly. Output only the translated question, one line."""


def cross_lang(q):
    """The question in the Gazette's other edition (FR <-> AR), for retrieval only (25 Nov: cross-language questions 9/15; many failures
    were articles printed only in the other edition). Returns (translation or None, cost)."""
    if os.environ.get("SANAD_XLANG", "0") != "1":
        return None, 0.0
    ar = len(re.findall(r"[\u0600-\u06FF]", q)) > len(re.findall(r"[A-Za-zÀ-ÿ]", q))
    try:
        out = llm.complete(XLANG_SYS.format(lang="French" if ar else "Arabic"), q, max_tokens=2000,
                           model=os.environ.get("SANAD_LLM_REWRITE_MODEL") or None)
    except Exception:
        return None, 0.0
    with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
        f.write(json.dumps({"host": __import__("socket").gethostname(), "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "xlang", "model": out["model"], "page": q[:60],
                            "in": out["in"], "out": out["out"], "cost_usd": out["cost_usd"], "latency_s": out["latency_s"]}) + "\n")
    lines = [l.strip() for l in out["text"].strip().split("\n") if l.strip()]
    t = lines[-1] if lines else ""
    return (t if 3 <= len(t) <= 600 else None), out["cost_usd"]


def answer_style(q):
    """Chat style (25 Nov): the answer's language is the question's (Haiku answered 24 of 61 Arabic questions in French) and the answer
    is short (Haiku hit the 3,000-token limit on 25 of 150; citizens need the essential first)."""
    ar = len(re.findall(r"[\u0600-\u06FF]", q)); lat = len(re.findall(r"[A-Za-zÀ-ÿ]", q))
    en = lat > ar and len(re.findall(r"\b(the|what|which|is|are|does|how|when|who|can|for|of)\b", q.lower())) >= 2
    lang = "ARABE (العربية)" if ar >= lat else ("ANGLAIS (English)" if en else "FRANÇAIS")
    return (f"\n\nCONSIGNES DE FORME : réponds entièrement en {lang}, la langue de la question (cite les extraits dans leur langue). "
            "Sois bref : d'abord la réponse en 2 ou 3 phrases, puis au plus 6 points avec leurs références [n] ; 300 mots au maximum. "
            "Si les extraits ne permettent pas de répondre, dis-le en une phrase et indique le texte le plus proche.")


def lang_rule(q):
    """27 Nov: the answer's language rule applies to EVERY answer (it was only inside the chat style: in the test run without that style,
    16 of 61 Arabic questions were answered mainly in French, judge 27 Nov). Same detection as answer_style."""
    ar = len(re.findall(r"[\u0600-\u06FF]", q)); lat = len(re.findall(r"[A-Za-zÀ-ÿ]", q))
    en = lat > ar and len(re.findall(r"\b(the|what|which|is|are|does|how|when|who|can|for|of)\b", q.lower())) >= 2
    lang = "ARABE (العربية)" if ar >= lat else ("ANGLAIS (English)" if en else "FRANÇAIS")
    return f"\n\nLANGUE : réponds entièrement en {lang}, la langue de la question (cite les extraits dans leur langue)."


def run(q, G, rows, V, bm, k_gazette=10, ledger=True, use_status=True, force_acts=None, retrieval_lock=None, style=None):
    box = {"held": bool(retrieval_lock and retrieval_lock.acquire())}
    try:
        return _run(q, G, rows, V, bm, k_gazette, ledger, use_status, force_acts, retrieval_lock, box,
                    style if style is not None else (answer_style(q) if os.environ.get("SANAD_ANSWER_STYLE") == "chat" else lang_rule(q)))
    finally:
        if box["held"]:
            retrieval_lock.release()


def _run(q, G, rows, V, bm, k_gazette, ledger, use_status, force_acts, retrieval_lock, box, style=""):
    trace = {"question": q, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    kb = ask.retrieve(q, rows, V, bm, k=8)
    lw, lt, ld = G.words(q), G.words(q, translate=True), G.dense(q)
    xq, xcost = cross_lang(q); trace["cross_lang"] = xq
    pages = rrf([lw, ld, lt])
    if xq:
        keep = pages[:max(1, k_gazette - 3)]
        pages = keep + [p for p in rrf([G.words(xq), G.dense(xq)]) if p not in keep][:k_gazette - len(keep)]
    else:
        pages = pages[:k_gazette]
    trace["retrieval"] = {"words": lw[:10], "translated": lt[:10], "dense": ld[:10], "fused": pages}
    ctx, srcs = [], []
    for h in kb:
        srcs.append({"kind": h[1], "source": h[2], "page": h[3]}); ctx.append(f"({h[1]} | {h[2]}{' p.' + str(h[3]) if h[3] is not None else ''})\n{h[5]}")
    stat = []
    for f, p in pages:
        bp = G.best_passage(f, p, q)
        if not bp:
            continue
        t, src, rel = bp
        srcs.append({"kind": "JO", "source": f, "page": p, "text_source": src, "digits_reliable": bool(rel)})
        on_page = texts_on_page(f, p)
        if on_page:
            t = label_articles(f, p, t)
        ctx.append(f"(JO | {f} p.{p} | {'chiffres fiables' if rel else 'chiffres à vérifier (ancienne OCR)'}"
                   + (f" | textes imprimés sur cette page : {on_page}" if on_page else "") + f")\n{t}")
        stat += G.status(f, p)
    try:
        Lg = live_articles(sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True))
        words = [w for w in re.findall(r"[\w\u0600-\u06FF]{4,}", q.lower()) if w not in STOPW][:12]
        hits = G.a.execute("select act_id from act_fts where act_fts match ? order by bm25(act_fts) limit 6",
                           (" OR ".join(f'"{w}"' for w in words),)).fetchall() if words else []
        rank_type = {"loi": 0, "ordonnance": 1, "décret": 2, "arrêté": 3, "décision": 4}
        hits = sorted([h[0] for h in hits], key=lambda a: rank_type.get(a.split(":")[1], 5))[:3]
        hits = list(dict.fromkeys(list(force_acts or []) + hits))[:4]
        trace["act_hits"] = hits
        for aid in hits:
            row = Lg.execute("select w.type_class, w.number, w.number_year, w.date, w.title, w.file, w.page, t.text from work w join act_text t using(act_id) where w.act_id=?", (aid,)).fetchone()
            if row:
                tc_, n_, y_, d_, ti_, f_, p_, tx_ = row
                qt = set(t for t in tokens(q) if t not in STOPW)
                arts = Lg.execute("select art_no, page, text from article where act_id=? order by rowid", (aid,)).fetchall()
                best = sorted(arts, key=lambda r: -len(qt & set(tokens(r[2]))))[:4]
                if ACT_ART == "dense" and len(arts) > 5:
                    import article_search
                    rids_ = [x[0] for x in Lg.execute("select rowid from article where act_id=? order by rowid", (aid,))]
                    ds = article_search.dense_sim(q, rids_)
                    if ds:
                        by_w = sorted(range(len(arts)), key=lambda j: -len(qt & set(tokens(arts[j][2]))))
                        by_d = sorted([j for j in range(len(arts)) if rids_[j] in ds], key=lambda j: -ds[rids_[j]])
                        best = [arts[j] for j in rrf([by_w[:30], by_d[:30]])[:ACT_ART_N]]
                chosen = sorted({r for r in best} | {r for r in arts[:1]}, key=lambda r: arts.index(r))
                body_ = "\n".join(f"[art. {r[0]}, p.{r[1]}] {r[2][:900]}" for r in chosen)[:ACT_CHARS] if arts else (tx_ or "")[:2200]
                srcs.append({"kind": "ACTE (articles)", "source": f_, "page": p_, "act": aid, "articles": [r[0] for r in chosen]})
                ctx.append(f"(ACTE | {tc_} {n_}-{y_} du {d_} | {f_} p.{p_} | articles les plus pertinents)\n{body_}")
                stat += G.status(f_, p_)
    except sqlite3.OperationalError:
        pass
    try:
        import article_search
        have = {s_.get("act") for s_ in srcs if s_.get("act")}
        arts_ = []
        hits_ = article_search.article_hits(q, max(4, ART_ACTS + 1), frozenset(STOPW))
        if xq:
            hx = article_search.article_hits(xq, max(4, ART_ACTS + 1), frozenset(STOPW))
            hits_ = [h for pair in zip(hits_, hx) for h in pair] + hits_[len(hx):] + hx[len(hits_):]
            hits_ = [h for i_, h in enumerate(hits_) if h[0] not in {x[0] for x in hits_[:i_]}]
        for aid, arts in hits_:
            if aid in have or not arts:
                continue
            w_ = live_articles(sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True)).execute(
                "select type_class, number, number_year, date, file, page from work where act_id=?", (aid,)).fetchone()
            if not w_:
                continue
            body_ = "\n".join(f"[{a['label'] or 'art. ' + str(a['no'])}, p.{a['page']}] {a['text'][:900]}" for a in arts)
            srcs.append({"kind": "ARTICLES", "source": w_[4], "page": arts[0]["page"] or w_[5], "act": aid, "articles": [a["no"] for a in arts]})
            ctx.append(f"(ARTICLES | {w_[0]} {w_[1]}-{w_[2]} du {w_[3]} | {w_[4]} p.{arts[0]['page'] or w_[5]} | articles les plus proches de la question)\n{body_}")
            arts_.append(aid)
            if len(arts_) >= ART_ACTS:
                break
        trace["article_hits"] = arts_
    except sqlite3.OperationalError:
        pass
    if DENSE_BLOCK > 0:
        try:
            import article_search, itertools
            shown = {(s_.get("act"), a_) for s_ in srcs for a_ in (s_.get("articles") or [])}
            rq = article_search.dense_rids(q, 40); rx = article_search.dense_rids(xq, 40) if xq else []
            Ld = live_articles(sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True))
            picked = []
            for rid in dict.fromkeys(r for pair in itertools.zip_longest(rq, rx) for r in pair if r):
                row = Ld.execute("select a.act_id, a.art_no, a.label, a.page, a.text, w.type_class, w.number, w.number_year, w.date, w.file, w.page "
                                 "from article a join work w using(act_id) where a.rowid=?", (rid,)).fetchone()
                if not row or (row[0], row[1]) in shown:
                    continue
                picked.append(row); shown.add((row[0], row[1]))
                if len(picked) >= DENSE_BLOCK:
                    break
            for aid, no, lab, pg, tx, tc_, n_, y_, d_, f_, wp in picked:
                srcs.append({"kind": "ARTICLES", "source": f_, "page": pg or wp, "act": aid, "articles": [no]})
                ctx.append(f"(ARTICLES | {tc_} {n_}-{y_} du {d_} | {f_} p.{pg or wp} | article proche par le sens)\n[{lab or 'art. ' + str(no)}, p.{pg or wp}] "
                           + re.sub(r"\s+", " ", tx or "")[:900])
            trace["dense_block"] = [f"{x[0]} art. {x[1]}" for x in picked]
        except (sqlite3.OperationalError, ImportError):
            pass
    acts, when = parse_question(q); trace["parsed"] = {"acts": acts, "date": when}
    L = live_articles(sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True))
    for tc, n, y in (acts[:3] if use_status else []):
        rows_ = L.execute("select act_id, file, page, date from work where type_class=? and number=? and number_year=?", (tc, n, y)).fetchall()
        ad_ = act_dates(q).get((tc, n, y))
        if ad_ and len(rows_) > 1:
            near_ = [r for r in rows_ if r[3] and abs(legal_graph._day(r[3]) - legal_graph._day(ad_)) <= 3]
            rows_ = near_ or rows_
        for aid, f, p, _d in rows_:
            bp = G.best_passage(f, p, q)
            if bp and (f, p) not in pages:
                srcs.insert(0, {"kind": "JO (acte cité)", "source": f, "page": p, "text_source": bp[1], "digits_reliable": bool(bp[2])})
                ctx.insert(0, f"(JO | {f} p.{p} | acte cité dans la question)\n{bp[0]}")
            st = legal_graph.status_at(L, aid, when or time.strftime("%Y-%m-%d"), act_date=act_dates(q).get((tc, n, y)))
            label = {"repealed": "ABROGÉ", "partly_repealed_contrary_provisions": "ABROGÉ EN PARTIE (dispositions contraires)", "amended": "MODIFIÉ",
                     "presumed_in_force": "PRÉSUMÉ EN VIGUEUR (aucune abrogation trouvée dans l'index)", "not_yet_published": "PAS ENCORE PUBLIÉ"}.get(st["status"], st["status"])
            at = "@" + aid.split("@", 1)[1] if "@" in aid else ""
            stat.insert(0, f"STATUT À LA DATE DU {when or 'jour'} : {tc} {n}-{y}{at} ({aid.split(':')[0].upper()}) → {label}. Preuves : " + " ; ".join(st["evidence"][:3]))
    for aid in (force_acts or []):
        st = legal_graph.status_at(L, aid, when or time.strftime("%Y-%m-%d"))
        label = {"repealed": "ABROGÉ", "partly_repealed_contrary_provisions": "ABROGÉ EN PARTIE (dispositions contraires)", "amended": "MODIFIÉ",
                 "presumed_in_force": "PRÉSUMÉ EN VIGUEUR (aucune abrogation trouvée dans l'index)", "not_yet_published": "PAS ENCORE PUBLIÉ"}.get(st["status"], st["status"])
        stat.append(f"STATUT À LA DATE DU {when or 'jour'} : {aid} → {label}. Preuves : " + " ; ".join(st["evidence"][:3]))
    stat = list(dict.fromkeys(stat))[:12]
    trace["status_lines"] = stat
    body = "\n\n".join(f"[{i + 1}] {c}" for i, c in enumerate(ctx)) + ("\n\n" + "\n".join(stat) if stat else "")
    if CUR.search(q + " " + body):
        body += "\n\n" + currency.prompt_rule("fr")
    t0 = time.time()
    if box["held"]:
        retrieval_lock.release(); box["held"] = False
    out = llm.complete(SYSTEM, f"EXTRAITS:\n{body}\n\nQUESTION: {q}{style}", max_tokens=int(os.environ.get("SANAD_MAX_TOKENS", "3000")))
    text, cost = out["text"], out["cost_usd"]
    if ledger:
        with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"host": __import__("socket").gethostname(), "ts": trace["ts"], "variant": "legal-agent", "model": out["model"], "page": q[:60], "in": out["in"],
                                "out": out["out"], "cost_usd": cost, "latency_s": out["latency_s"], "stop": out["stop"]}) + "\n")
    trace.update(answer=text, sources=srcs, cost_usd=round(cost + xcost, 5), model=out["model"], verify=verify(text, body + "\nQUESTION: " + q),
                 context=body, system_prompt_sha256=__import__("hashlib").sha256(SYSTEM.encode()).hexdigest())
    return trace


def verify(answer, context):
    """DF2 F5 (30 Nov 2026; french-numbers-money.md §2): _verify_strict, then a number that the answer PRESENTS as a currency conversion of an
    amount of the extracts (exact ÷ 10 old -> new UM, ÷ 5 / ÷ 50 CFA, x 10 new -> old; a currency unit after it and a conversion cue such as
    "soit", "MRU", "nouvelles" near it: currency.converted_numbers) is 'converted', not 'unsupported': the NOTE MONÉTAIRE asks the model to
    convert, and the strict check flagged every correct conversion. An invented figure, an act number or a length stays unsupported."""
    r = _verify_strict(answer, context)
    if r["ok"]:
        return r
    conv = set(currency.converted_numbers(answer, r["unsupported_numbers"], context))
    r["converted_numbers"] = [n for n in r["unsupported_numbers"] if n in conv]
    r["unsupported_numbers"] = [n for n in r["unsupported_numbers"] if n not in conv]
    r["ok"] = not r["unsupported_numbers"] and not r["unsupported_act_numbers"]
    return r


def _verify_strict(answer, context):
    """Numbers (>= 3 digits, spaces/dots inside amounts removed) and act numbers (NNN-YYYY in either order) of the answer that do
    not occur in the extracts given to the model."""
    AMT = re.compile(r"(?<![\d,])\d{1,3}(?:(?:[ \u202f\u00a0]|\.\s?)\d{3})+(?![\d])")
    norm = lambda s: AMT.sub(lambda m: re.sub(r"\D", "", m.group(0)), s.translate(DIG))
    a, c = norm(answer), norm(context)
    cnums = set(re.findall(r"\d+", c))
    acts = re.findall(r"(?<!\d)(\d{1,4})\s*[-–—/]\s*((?:19|20)\d{2})(?!\d)|(?<!\d)((?:19|20)\d{2})\s*[-–—/]\s*(\d{1,4})(?!\d)", a)
    bad_acts = []
    for x, y, y2, x2 in acts:
        n, yr = (x, y) if x else (x2, y2)
        if re.fullmatch(r"(?:19|20)\d{2}", n):
            continue
        yy = yr[2:]
        if not re.search(rf"(?<!\d)0*{int(n)}\s*[-–—/.]?\s*(?:{yr}|{yy})(?!\d)|(?<!\d)(?:{yr}|{yy})\s*[-–—/.]?\s*0*{int(n)}(?!\d)", c):
            bad_acts.append(f"{n}-{yr}")
    raw = set(re.findall(r"\d+", context.translate(DIG)))
    allc = {x.lstrip("0") for x in cnums | raw}
    bad_nums = sorted({n for n in re.findall(r"\d{3,}", a) if n.lstrip("0") not in allc})
    return {"unsupported_numbers": bad_nums[:20], "unsupported_act_numbers": sorted(set(bad_acts))[:20],
            "ok": not bad_nums and not bad_acts}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("q", nargs="+"); ap.add_argument("--no-dense", action="store_true"); ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    rows, V = ask.load(); bm = ask.BM25([r[5] for r in rows]); G = Gazette(dense=not a.no_dense)
    t = run(" ".join(a.q), G, rows, V, bm)
    if a.json:
        print(json.dumps(t, ensure_ascii=False, indent=1)); return
    print(t["answer"]); print("\nSOURCES:")
    for i, s in enumerate(t["sources"]):
        print(f"[{i + 1}] {s['kind']} | {s['source']} {('p.' + str(s['page'])) if s.get('page') is not None else ''}")
    for s in t["status_lines"]:
        print(s)
    print("VERIFY:", t["verify"], f"(cost ${t['cost_usd']})")


if __name__ == "__main__":
    main()
