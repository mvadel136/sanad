"""Cross-article analysis layer (plan B3) -- shared helpers. FREE candidate generation only.
Read-only on every database (sqlite opened with mode=ro). No paid model calls.

Grounded in:
  RESEARCH-CROSS-ARTICLE-2026-11-29.md  (two-stage retrieve->judge; MinHash-LSH 256perm/0.90 UNION BGE-M3;
                                         don't normalize away case/punctuation; near-dup confirmed on TEXT not embeddings)
  RESEARCH-CONFLICTS-2026-11-25.md      (never all-pairs-LLM; group card values by procedure/subject key;
                                         both-in-force / not-an-erratum / lex superior-posterior-specialis checklist 2.4)
"""
import os, re, json, sqlite3, unicodedata, collections

DATA = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
LG   = f"{DATA}/legal_graph.sqlite"
CARDS= f"{DATA}/cards.sqlite"
CATS = f"{DATA}/categories.sqlite"
VEC  = f"{DATA}/vectors-bge-m3-ft/vectors/bge-m3.f16.npy"
VIDS = f"{DATA}/vectors-bge-m3-ft/vectors/ids.json"
OUT  = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/04-analyse/findings/cross-article")


def ro(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def norm(s):
    """lowercase, strip accents, collapse whitespace. For KEYS/COMPARISON only -- never applied to the raw text we hash."""
    s = unicodedata.normalize("NFKD", str(s).lower().replace("’", "'").replace("`", "'"))
    return re.sub(r"\s+", " ", "".join(ch for ch in s if not unicodedata.combining(ch))).strip(" .'\"")


def namekey(s):
    return re.sub(r"[^a-z0-9]+", " ", norm(s)).strip()


def word_shingles(text, k=5):
    """Set of word k-grams of the RAW text. Whitespace split only: case and punctuation are preserved on purpose
    (RESEARCH-CROSS-ARTICLE: 'DON'T normalize away case/punctuation; capitalization and punctuation carry meaning')."""
    toks = text.split()
    if len(toks) < k:
        return {" ".join(toks)} if toks else set()
    return {" ".join(toks[i:i + k]) for i in range(len(toks) - k + 1)}


def jaccard(a, b):
    if not a or not b:
        return 0.0
    i = len(a & b)
    return i / (len(a) + len(b) - i)


def cnc(act_id):
    """'fr:decret:174-1965' -> 'decret:174-1965' (edition-stripped class:number-year key)."""
    return act_id.split(":", 1)[1] if ":" in act_id else act_id


RANK = {
    "constitution": 0, "traite": 1, "loi organique": 2, "loi": 3, "ordonnance": 3,
    "decret": 4, "arrete": 5, "decision": 6, "deliberation": 6, "circulaire": 7,
}


def rank_of(type_class):
    return RANK.get(norm(type_class or ""), 9)


def load_work_meta():
    """act_id -> dict(edition,type_class,number,number_year,date,title,twin). Plus twin-pair set (edition-pairs of same act)."""
    meta, twin = {}, {}
    con = ro(LG)
    for aid, ed, tc, num, ny, date, title, tw in con.execute(
            "SELECT act_id,edition,type_class,number,number_year,date,title,twin_act_id FROM work"):
        meta[aid] = dict(edition=ed, type_class=tc, number=num, number_year=ny, date=date, title=title, twin=tw)
        if tw:
            twin[aid] = tw
    con.close()
    return meta, twin


def is_twin(a, b, twin):
    return twin.get(a) == b or twin.get(b) == a


def load_articles(min_len=0, with_text=True):
    """rowid -> dict(act_id,art_no,label,page,text). rowid == BGE-M3 vector id (ids.json)."""
    con = ro(LG)
    cols = "rowid,act_id,art_no,label,page" + (",text" if with_text else "")
    q = f"SELECT {cols} FROM article"
    if min_len:
        q += f" WHERE length(text)>={min_len}"
    out = {}
    for row in con.execute(q):
        d = dict(act_id=row[1], art_no=row[2], label=row[3], page=row[4])
        if with_text:
            d["text"] = row[5]
        out[row[0]] = d
    con.close()
    return out


def load_act_status():
    con = ro(CATS)
    st = {aid: (status, on_date) for aid, status, on_date in con.execute("SELECT act_id,status,on_date FROM act_status")}
    con.close()
    return st


def load_repeal_pairs():
    """set of (repealer_cnc, target_cnc) from event table (any repeals* kind). cnc = edition-stripped class:number-year."""
    con = ro(LG)
    pairs = set()
    for kind, aid, tc, tn, ty in con.execute(
            "SELECT kind,act_id,target_class,target_number,target_year FROM event WHERE kind LIKE 'repeals%'"):
        if tc and tn:
            tgt = f"{tc}:{tn}-{ty}" if ty not in (None, "", "None") else f"{tc}:{tn}-None"
            pairs.add((cnc(aid), tgt))
    con.close()
    return pairs


def one_repeals_other(a, b, repeal_pairs):
    ca, cb = cnc(a), cnc(b)
    return (ca, cb) in repeal_pairs or (cb, ca) in repeal_pairs


def clip(s, n=600):
    return (s or "").replace("\n", " ").strip()[:n]
