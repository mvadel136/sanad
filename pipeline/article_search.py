"""Article-level search shared by the citizen app (texts mode) and the AI assistant (legal_agent.py context).
Index: articles-fts.sqlite (article_index.py). Normalised words + FR<->AR lexicon + a small hand list of everyday -> legal words; rare words
weigh more (document frequency); acts about named persons pushed down; laws before decrees before orders; newer texts first among equals.
"""
import functools, json, math, os, re, sqlite3

from textnorm import tokens
from live_view import live_articles

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
STOPW = None
AR = sqlite3.connect(f"file:{os.environ.get('SANAD_ARTFTS') or os.path.join(D, 'articles-fts.sqlite')}?mode=ro", uri=True, check_same_thread=False)
L = live_articles(sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True, check_same_thread=False))
_CP = os.path.join(D, "cards.sqlite")
CARDS = sqlite3.connect(f"file:{_CP}?mode=ro", uri=True, check_same_thread=False) if os.path.exists(_CP) else None
CARDW = float(os.environ.get("SANAD_CARDW", "0"))


DENSE = os.environ.get("SANAD_DENSE", "0") == "1"
DENSEW = float(os.environ.get("SANAD_DENSEW", "1"))
_DN = {}


_FT_ONNX = os.path.join(D, "models", "bge-m3-sanad-ft", "onnx", "model.onnx")
_FT_VEC = os.path.join(D, "vectors-bge-m3-ft", "vectors")
_USE_FT = os.environ.get("SANAD_FT", "1") == "1" and os.path.exists(_FT_ONNX) and os.path.exists(os.path.join(_FT_VEC, "bge-m3.f16.npy"))
MODEL_GLOB = os.environ.get("SANAD_BGE_DIR") or (_FT_ONNX if _USE_FT else "~/.cache/huggingface/hub/models--BAAI--bge-m3/snapshots/*/onnx/model.onnx")
VEC_DIR = os.environ.get("SANAD_VEC_DIR") or (_FT_VEC if _USE_FT else os.path.join(D, "vectors-bge-m3", "vectors"))
PER_ACT = int(os.environ.get("SANAD_PER_ACT", "2"))
HYPEW = float(os.environ.get("SANAD_HYPEW", "0"))
_QV_OVERRIDE = {}


def qvec(q):
    """BGE-M3 dense vector of the question (normalised), or None when the model is not available."""
    np_ = _DN.get("np")
    if q in _QV_OVERRIDE:
        import numpy as np_
        v = np_.asarray(_QV_OVERRIDE[q], dtype=np_.float32); return v / np_.linalg.norm(v)
    if not _load_dense():
        return None
    np_ = _DN["np"]; e = _DN["tok"].encode(q)
    v = _DN["s"].run(["sentence_embedding"], {"input_ids": np_.array([e.ids], dtype=np_.int64), "attention_mask": np_.array([e.attention_mask], dtype=np_.int64)})[0][0]
    return v / np_.linalg.norm(v)


def _load_dense(model=True):
    if "V" not in _DN:
        import glob, numpy as np
        vd = VEC_DIR
        _DN["V"] = np.load(os.path.join(vd, "bge-m3.f16.npy")).astype(np.float32)
        _DN["ids"] = np.array(json.load(open(os.path.join(vd, "ids.json")))["ids"]); _DN["np"] = np
    if model and "s" not in _DN:
        import glob, onnxruntime as ort
        from tokenizers import Tokenizer
        mp = glob.glob(os.path.expanduser(MODEL_GLOB))
        if not mp:
            return False
        so = ort.SessionOptions(); so.intra_op_num_threads = int(os.environ.get("SANAD_DENSE_THREADS", "4"))
        _DN["s"] = ort.InferenceSession(mp[0], so, providers=["CPUExecutionProvider"])
        _DN["tok"] = Tokenizer.from_file(os.path.join(os.path.dirname(mp[0]), "tokenizer.json")); _DN["tok"].enable_truncation(512)
    return True


def hype_rids(v, k=100):
    """Articles whose card questions are closest in meaning to the question (HyPE, question-to-question matching), best first."""
    if v is None:
        return []
    if "HQ" not in _DN:
        import numpy as np
        hd = os.path.join(D, "vectors-bge-m3", "cardq")
        if not os.path.exists(os.path.join(hd, "cardq.f16.npy")):
            _DN["HQ"] = None; return []
        _DN["HQ"] = np.load(os.path.join(hd, "cardq.f16.npy")).astype(np.float32); _DN["HR"] = json.load(open(os.path.join(hd, "rids.json")))["rids"]
    if _DN["HQ"] is None:
        return []
    import numpy as np
    sc = _DN["HQ"] @ v; top = np.argpartition(-sc, k * 3)[:k * 3]; top = top[np.argsort(-sc[top])]
    return list(dict.fromkeys(_DN["HR"][i] for i in top))[:k]


def dense_rids(q, k=200):
    """Article rowids closest in meaning (BGE-M3 dense, ONNX on CPU; vectors of the 173,698 general-text articles, computed on Kaggle)."""
    if not DENSE:
        return []
    if q in _QV_OVERRIDE:
        _load_dense(model=False); np = _DN["np"]; v = qvec(q)
        sc = _DN["V"] @ v; top = np.argpartition(-sc, k)[:k]; top = top[np.argsort(-sc[top])]
        return [int(_DN["ids"][i]) for i in top]
    if not _DN:
        import glob, numpy as np, onnxruntime as ort
        from tokenizers import Tokenizer
        mp = glob.glob(os.path.expanduser(MODEL_GLOB))
        if not mp:
            return []
        so = ort.SessionOptions(); so.intra_op_num_threads = int(os.environ.get("SANAD_DENSE_THREADS", "4"))
        _DN["s"] = ort.InferenceSession(mp[0], so, providers=["CPUExecutionProvider"])
        _DN["tok"] = Tokenizer.from_file(os.path.join(os.path.dirname(mp[0]), "tokenizer.json")); _DN["tok"].enable_truncation(512)
        vd = VEC_DIR
        _DN["V"] = np.load(os.path.join(vd, "bge-m3.f16.npy")).astype(np.float32)
        _DN["ids"] = np.array(json.load(open(os.path.join(vd, "ids.json")))["ids"]); _DN["np"] = np
    np = _DN["np"]; e = _DN["tok"].encode(q)
    v = _DN["s"].run(["sentence_embedding"], {"input_ids": np.array([e.ids], dtype=np.int64), "attention_mask": np.array([e.attention_mask], dtype=np.int64)})[0][0]
    sc = _DN["V"] @ (v / np.linalg.norm(v))
    top = np.argpartition(-sc, k)[:k]; top = top[np.argsort(-sc[top])]
    return [int(_DN["ids"][i]) for i in top]


def card_acts(allt, n=8):
    """Acts whose knowledge card (questions in everyday words, keywords, summaries) matches the question: [(act_id, article_hint)]."""
    if not CARDS or not allt:
        return []
    try:
        rows = CARDS.execute("select act_id, field, text, bm25(cardq) from cardq where cardq match ? order by bm25(cardq) limit 60",
                             (" OR ".join(f'"{t}"' for t in allt),)).fetchall()
    except sqlite3.OperationalError:
        return []
    out, seen = [], set()
    for aid, field, text, bm in rows:
        if aid in seen:
            continue
        seen.add(aid); out.append(aid)
        if len(out) >= n:
            break
    return out
AR.execute("create virtual table if not exists temp.artvocab using fts5vocab(main, art, row)")
N_ART = AR.execute("select count(*) from art").fetchone()[0]
_L = json.load(open(os.environ.get("SANAD_LEXICON") or os.path.join(D, "lexicon-fr-ar.json"))); LEX = {**_L["fr2ar"], **_L["ar2fr"]}


@functools.lru_cache(20000)
def idf(t):
    r = AR.execute("select doc from temp.artvocab where term=?", (t,)).fetchone()
    return math.log(1 + N_ART / (1 + (r[0] if r else 0)))


SYN = {
    "maternité": "accouchement couches grossesse", "majorité": "majeur dix-huit ans accomplies", "âge": "ans accomplis",
    "smig": "salaire minimum interprofessionnel garanti", "salaire minimum": "smig interprofessionnel garanti horaire",
    "salarié": "travailleur employeur contrat de travail", "congé annuel": "congé payé jours ouvrables par mois de service effectif",
    "congés payés": "congé payé jours ouvrables par mois de service effectif", "vol": "soustrait frauduleusement", "voler": "soustrait frauduleusement",
    "licenciement": "rupture contrat travail licencier", "divorce": "répudiation dissolution mariage", "héritage": "succession héritier",
    "عطلة": "إجازة رخصة", "الأمومة": "الوضع الولادة الحمل", "السرقة": "سرق اختلس vol soustrait frauduleusement", "سرقة": "سرق اختلس vol soustrait frauduleusement",
    "الحد الأدنى للأجور": "الأجر الأدنى المضمون smig", "العطلة السنوية": "إجازة مدفوعة الأجر congé payé",
    "الرشد": "ثماني عشرة سنة",
    "يخدم": "تشغيل العمل الشغل", "نخدم": "تشغيل العمل الشغل", "يخدمو": "تشغيل العمل", "خدمة": "العمل الشغل",
    "ولدي": "الأطفال طفل", "بنتي": "الأطفال طفل", "اولادي": "الأطفال", "وليداتي": "الأطفال",
    "يكدر": "يجوز يحق", "نكدر": "يجوز يحق", "الحانوت": "مؤسسة محل", "فالحانوت": "مؤسسة محل",
    "جمعية": "الجمعيات جمعيات association", "جمعيه": "الجمعيات جمعيات association", "نأسسو": "تأسيس إنشاء", "نأسس": "تأسيس إنشاء",
    "couper": "fractionné continu fraction", "morceaux": "fractionné continu fraction", "fractionner": "fractionné continu fraction",
    "diviser": "fractionné continu fraction", "تقسيم": "تجزئتها تجزئة متواصلة الأجزاء", "يقسم": "تجزئتها تجزئة متواصلة الأجزاء",
    "تجزئة": "تجزئتها متواصلة الأجزاء",
    "الطلاك": "الطلاق", "طلكني": "الطلاق", "مرتي": "الزوجة", "راجلي": "الزوج", "خلاص": "الأجر الراتب", "اجرتي": "الأجر", "سن": "سنة كاملة", "الطلاق": "طلاق الطلاق", "الميراث": "التركة الإرث الورثة", "الراتب": "الأجر الراتب",
}


NOT_IF = {"جمعية": ("الجمعية الوطنية", "جمعية وطنية"), "جمعيه": ("الجمعيه الوطنيه",)}


def expand(q):
    low = q.lower()
    return " ".join(v for k, v in SYN.items() if k in low and not any(x in low for x in NOT_IF.get(k, ())))


CODE = re.compile(r"\bcode\b|statut g[ée]n[ée]ral|مدونة|النظام الأساسي العام|القانون الجنائي", re.I)


LEXMIN = float(os.environ.get("SANAD_LEXMIN", "0.5"))
LANGW = float(os.environ.get("SANAD_LANGW", "1.0"))
QSTOP = set(tokens("combien faut peut peux puis dois doit doivent comment pourquoi quand quoi "
                   "كم ماذا هل متى كيف لماذا شنهو شنو اشنهو اشحال يلزمنا يلزم يكدر نكدر"))
APPLIC = re.compile(r"application|d[ée]cret d.application|modalit[ée]s|تطبيق|يحدد طرق|كيفيات", re.I)
_TT = {}
TITLE_W = 0.0


@functools.lru_cache(50000)
def kind_weight(aid):
    """Codes and general statutes first (what a citizen needs); a text known to be repealed today pushed down."""
    r = L.execute("select title from work where act_id=?", (aid,)).fetchone()
    w = 1.3 if r and CODE.search(r[0] or "") and not APPLIC.search(r[0] or "") else 1.0
    _TT[aid] = set(tokens(r[0] or "")) if r else set()
    try:
        import legal_graph, time
        if legal_graph.status_at(L, aid, time.strftime("%Y-%m-%d"))["status"] == "repealed":
            w *= 0.4
    except Exception:
        pass
    return w


def dense_sim(q, rids):
    """{rowid: cosine} between the question and these articles (fine-tuned vectors; articles without a vector are left out). F7, 26 Nov."""
    if not DENSE or not rids:
        return {}
    v = qvec(q)
    if v is None:
        return {}
    if "pos" not in _DN:
        _DN["pos"] = {int(r): i for i, r in enumerate(_DN["ids"])}
    pos = _DN["pos"]
    return {r: float(_DN["V"][pos[r]] @ v) for r in rids if r in pos}


def article_hits(q, n_acts=4, stopw=frozenset()):
    """Articles that match the question (normalised words + FR<->AR lexicon), grouped by act. General rules first: an act that
    names private persons (appointments, naturalisations...) is pushed down; laws rank above decrees, decrees above orders."""
    qt = [t for t in dict.fromkeys(tokens(q)) if t not in stopw and t not in QSTOP and len(t) > 1]
    tr = list(dict.fromkeys(a for t in qt for a, d in LEX.get(t, [])[:2] if d >= LEXMIN))
    tr += [t for t in tokens(expand(q)) if t not in stopw and t not in qt]
    allt = list(dict.fromkeys(qt + tr))[:40]
    if not allt:
        return []
    try:
        rows = AR.execute("select act_id, art_rowid, trank, individual, bm25(art), toks from art where art match ? order by bm25(art) limit 1500",
                          (" OR ".join(f'"{t}"' for t in allt),)).fetchall()
    except sqlite3.OperationalError:
        return []
    qs, ts = set(qt), set(tr)
    qlang = "ar" if len(re.findall(r"[\u0600-\u06FF]", q)) > len(re.findall(r"[A-Za-zÀ-ÿ]", q)) else "fr"
    scored = []
    for aid, rid, trank, ind, bm, toks in rows:
        tk = set(toks.split())
        cover = sum(idf(t) for t in qs & tk) + 0.7 * sum(idf(t) for t in ts & tk)
        yr = re.search(r"-((?:19|20)\d{2})$", aid)
        recent = 1 + 0.2 * max(0, int(yr.group(1)) - 1960) / 66 if yr else 1
        kw = kind_weight(aid) * (LANGW if aid[:2] == qlang else 1.0)
        tcov = sum(idf(t) for t in (qs | ts) & _TT.get(aid, set()))
        sc = (-bm) * (0.35 if ind else 1.0) * (1 - 0.1 * int(trank)) * (1 + cover) * recent * kw * (1 + TITLE_W * tcov)
        scored.append((sc, aid, rid))
    scored.sort(reverse=True)
    if DENSE:
        dr = dense_rids(q)
        word_rank = [rid for _, _, rid in scored]
        f = {}
        for k_, rid in enumerate(word_rank[:300]):
            f[rid] = f.get(rid, 0) + 1 / (60 + k_)
        for k_, rid in enumerate(dr):
            f[rid] = f.get(rid, 0) + DENSEW / (60 + k_)
        hr = hype_rids(qvec(q)) if HYPEW > 0 else []
        for k_, rid in enumerate(hr):
            f[rid] = f.get(rid, 0) + HYPEW / (60 + k_)
        aid_of = {rid: aid for _, aid, rid in scored}
        for rid in list(dr) + list(hr):
            if rid not in aid_of:
                r_ = L.execute("select act_id from article where rowid=?", (rid,)).fetchone()
                if r_:
                    aid_of[rid] = r_[0]
        scored = [(f[rid], aid_of[rid], rid) for rid in sorted(f, key=lambda x: -f[x]) if rid in aid_of]
    if CARDW > 0:
        act_rank = list(dict.fromkeys(aid for _, aid, _ in scored))
        cards_rank = card_acts(allt)
        fused = {}
        for k, aid in enumerate(act_rank[:60]):
            fused[aid] = fused.get(aid, 0) + 1 / (60 + k)
        for k, aid in enumerate(cards_rank):
            fused[aid] = fused.get(aid, 0) + CARDW / (60 + k)
        best_rid = {}
        for sc, aid, rid in scored:
            best_rid.setdefault(aid, []).append(rid)
        for aid in cards_rank:
            if aid not in best_rid:
                arts = L.execute("select rowid, text from article where act_id=?", (aid,)).fetchall()
                qs_ = set(qt) | set(tr)
                arts.sort(key=lambda r: -len(qs_ & set(tokens(r[1] or ""))))
                best_rid[aid] = [r[0] for r in arts[:2]]
        order_f = sorted(fused, key=lambda x: -fused[x])
        scored = [(0, aid, rid) for aid in order_f for rid in best_rid.get(aid, [])]
    by, order = {}, []
    for sc, aid, rid in scored:
        if aid not in by:
            if len(order) >= n_acts:
                continue
            by[aid] = []; order.append(aid)
        if len(by[aid]) < PER_ACT:
            by[aid].append(rid)
    out = []
    for aid in order:
        arts = []
        for rid in by[aid]:
            r = L.execute("select art_no, label, page, text from article where rowid=?", (rid,)).fetchone()
            if r:
                tx = re.sub(r"\s+", " ", r[3]).strip()
                if r[1] and tx.startswith(r[1].strip()):
                    tx = tx[len(r[1].strip()):].lstrip(" :.-—–")
                arts.append({"no": r[0], "label": r[1], "page": r[2], "text": tx[:900]})
        out.append((aid, arts))
    return out


