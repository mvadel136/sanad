"""IGE legal assistant (prototype): hybrid retrieval over 06-base-assistant + answer with citations (Claude Sonnet 5.5, Bedrock EU).
Usage: ./sanad-run uv run --with boto3 --with numpy python ask.py "Quel texte permet à l'IGE de requérir la police économique ?"
Answers ONLY from the retrieved passages, cites [n] passages with their Gazette issue/page, says when it is not found.
"""
import json, math, os, re, sqlite3, sys, time, collections
import boto3, numpy as np
from botocore.config import Config

HERE = os.path.dirname(os.path.abspath(__file__))
KB = os.environ.get("SANAD_KB") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/06-base-assistant")
MODEL = ("eu.anthropic.claude-sonnet-5-5", 2.2, 11.0)
SYSTEM = """Tu es l'assistant juridique de l'Inspection Générale d'État (IGE) de Mauritanie.
Réponds UNIQUEMENT à partir des extraits fournis (Journal officiel et site ige.mr). Règles :
- Réponds dans la langue de la question (français ou arabe).
- Cite chaque fait avec le numéro de l'extrait entre crochets, ex. [3], et indique le texte (type, numéro, date) quand il est connu.
- Recopie les numéros, dates et montants exactement comme dans les extraits ; n'invente rien.
- Si les extraits ne permettent pas de répondre, dis-le clairement (« Non trouvé dans les textes disponibles ») au lieu de deviner.
- Les extraits viennent d'une lecture OCR : signale un doute si un chiffre paraît incohérent.
- Chronologie : quand plusieurs textes se succèdent (création, réorganisation, abrogation, modification), indique le texte
  EN VIGUEUR aujourd'hui (le plus récent non abrogé, voir les extraits « CHRONOLOGIE ») et cite les textes antérieurs abrogés ou
  modifiés avec leur date. Ne présente jamais un texte abrogé comme applicable.
- Question datée (« en 2019 », « à la date de… », « entre… et… ») : réponds avec le texte APPLICABLE À CETTE DATE (extraits
  « STATUT JURIDIQUE PAR DATE » : applicable du … au …), puis indique brièvement ce qui l'a remplacé ensuite.
- Tableaux budgétaires : distingue le total du chapitre (ex. « Chap 09 IGE ») de ses parties (personnel, biens et services) et
  dis lequel tu donnes ; une loi de finances rectificative peut ne montrer qu'une partie. Préfère la loi de finances initiale
  pour « le budget de l'année » et donne aussi la rectification si elle existe."""

_c = None


def client():
    global _c
    if _c is None:
        _c = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(retries={"max_attempts": 3}, read_timeout=300))
    return _c


def load():
    db = sqlite3.connect(os.path.join(KB, "rag.sqlite"), check_same_thread=False)
    rows = db.execute("select id, kind, source, page, lang, text from passage order by id").fetchall()
    V = np.load(os.path.join(KB, "vectors.npy"))
    return rows, V


def tokenize(s):
    s = s.lower()
    return re.findall(r"[a-zàâçéèêëîïôûùüÿœ]+|[ء-ي]+|\d+", s)


class BM25:
    def __init__(self, docs, k1=1.4, b=0.75):
        self.toks = [tokenize(d) for d in docs]; self.N = len(docs)
        self.avg = sum(len(t) for t in self.toks) / self.N; self.k1, self.b = k1, b
        df = collections.Counter(w for t in self.toks for w in set(t))
        self.idf = {w: math.log(1 + (self.N - n + 0.5) / (n + 0.5)) for w, n in df.items()}
        self.tf = [collections.Counter(t) for t in self.toks]

    def scores(self, q):
        qt = [w for w in tokenize(q) if w in self.idf]
        out = np.zeros(self.N, dtype=np.float32)
        for i, tf in enumerate(self.tf):
            L = len(self.toks[i]); s = 0.0
            for w in qt:
                f = tf.get(w)
                if f:
                    s += self.idf[w] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * L / self.avg))
            out[i] = s
        return out


def retrieve(q, rows, V, bm, k=16):
    sparse = bm.scores(q); lists = [(sparse, 1.0)]
    if os.environ.get("SANAD_KB_DENSE", "cohere") != "off":
        try:
            body = json.dumps({"texts": [q], "input_type": "search_query", "embedding_types": ["float"], "output_dimension": 1024})
            r = client().invoke_model(modelId="eu.cohere.embed-v4:0", body=body, contentType="application/json", accept="application/json")
            qv = np.array(json.loads(r["body"].read())["embeddings"]["float"][0], dtype=np.float32); qv /= np.linalg.norm(qv)
            lists.append((V @ qv, 1.0))
        except Exception:
            pass
    rank = collections.defaultdict(float)
    for arr, w in lists:
        for pos, i in enumerate(np.argsort(-arr)[:60]):
            rank[int(i)] += w / (60 + pos)
    for i in list(rank):
        if rows[i][1] in ("act_card", "timeline", "verified_findings", "act_status"):
            rank[i] *= 1.15
    out, per_source = [], collections.Counter()
    for i, _ in sorted(rank.items(), key=lambda x: -x[1]):
        if per_source[rows[i][2]] >= 3:
            continue
        out.append(rows[i]); per_source[rows[i][2]] += 1
        if len(out) == k:
            break
    return out


def answer(q, rows, V, bm, ledger=True):
    hits = retrieve(q, rows, V, bm)
    ctx = "\n\n".join(f"[{n + 1}] ({h[1]} | {h[2]}{' p.' + str(h[3]) if h[3] is not None else ''})\n{h[5]}" for n, h in enumerate(hits))
    t0 = time.time()
    r = client().converse(modelId=MODEL[0], system=[{"text": SYSTEM}],
                          messages=[{"role": "user", "content": [{"text": f"EXTRAITS:\n{ctx}\n\nQUESTION: {q}"}]}],
                          inferenceConfig={"maxTokens": 1500})
    u = r["usage"]; cost = (u["inputTokens"] * MODEL[1] + u["outputTokens"] * MODEL[2]) / 1e6
    text = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
    if ledger:
        with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "ask", "model": "sonnet-5.5",
                                "page": q[:60], "in": u["inputTokens"], "out": u["outputTokens"], "cost_usd": round(cost, 6),
                                "latency_s": round(time.time() - t0, 1), "stop": r.get("stopReason")}) + "\n")
    return text, hits, cost


if __name__ == "__main__":
    rows, V = load(); bm = BM25([r[5] for r in rows])
    q = " ".join(sys.argv[1:])
    text, hits, cost = answer(q, rows, V, bm)
    print(text); print("\nSOURCES:")
    for n, h in enumerate(hits):
        print(f"[{n + 1}] {h[1]} | {h[2]} {('p.' + str(h[3])) if h[3] is not None else ''}")
    print(f"(cost ${cost:.4f})")
