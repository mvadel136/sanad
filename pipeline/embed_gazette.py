"""Phase 7: Cohere Embed v4 vectors for the WHOLE Gazette text (best text per page, from export_gazette.py). Resumable.
Input : ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte/gazette.sqlite (table page)
Output: same folder:
  passages.sqlite   passage(id, file, page, lang, year, issue, text_source, digits_reliable, part, text)
  vectors-int8.npy  int8 [n, 1024] (Cohere int8 embeddings, cosine-ready after /127 scaling; ~1 KB per passage)
  shards/           one .npy per 2,048 passages while running (resume after a network drop or a session expiry)
Each passage starts with "[Journal Officiel n° X (YYYY), édition arabe|française, page PDF p]" (contextual prefix).
Usage: ./sanad-run uv run -q --with boto3 --with numpy python embed_gazette.py --stop-usd 1200 [--plan]
Price: $0.12 / 1M input tokens (eu-central-1). Every call batch is logged in ledger.jsonl (variant embed-gazette).
"""
import argparse, json, os, re, sqlite3, sys, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
SH = os.path.join(OUT, "shards")
PRICE = 0.12
SHARD = 2048
sys.path.insert(0, HERE)
from build_rag import chunks


def passages():
    c = sqlite3.connect(f"file:{os.path.join(OUT, 'gazette.sqlite')}?mode=ro", uri=True)
    rows = []
    for fn, p, lang, year, issue, src, rel, text in c.execute(
            "select file, page, lang, year, issue, text_source, digits_reliable, text from page order by file, page"):
        if not text or src == "none":
            continue
        m = re.search(r"jo-+(\d{4})-(\d+(?:-\d+)?(?:-bis)?)", fn)
        pre = (f"[Journal Officiel n° {m.group(2)} ({m.group(1)}), édition {'arabe' if lang == 'ar' or fn.endswith('-ar.pdf') else 'française'}, page PDF {p}] "
               if m else f"[{fn}, page PDF {p}] ")
        for i, ch in enumerate(chunks(text)):
            rows.append((fn, p, lang, year, issue, src, rel, i, pre + ch))
    return rows


def ledger_total():
    return sum(json.loads(l)["cost_usd"] for l in open(os.path.join(HERE, "ledger.jsonl")))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stop-usd", type=float, required=True); ap.add_argument("--plan", action="store_true")
    a = ap.parse_args()
    rows = passages()
    est_tok = sum(len(r[8][:6000]) for r in rows) / 2.5
    print(f"{len(rows)} passages; ~{est_tok / 1e6:.1f} M tokens; estimated ${est_tok / 1e6 * PRICE:.2f}", flush=True)
    if a.plan:
        return
    assert os.environ.get("SANAD_AWS") == "1"
    assert ledger_total() + est_tok / 1e6 * PRICE * 1.5 < a.stop_usd, "budget"
    import boto3
    from botocore.config import Config
    client = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(retries={"max_attempts": 3}, read_timeout=120))
    os.makedirs(SH, exist_ok=True)
    meta = os.path.join(SH, "meta.json")
    if os.path.exists(meta) and json.load(open(meta))["n"] != len(rows):
        sys.exit("shards were made from a different text export: delete shards/ first")
    json.dump({"n": len(rows)}, open(meta, "w"))
    for s in range(0, len(rows), SHARD):
        fp = os.path.join(SH, f"{s // SHARD:05d}.npy")
        if os.path.exists(fp):
            continue
        if ledger_total() > a.stop_usd - 1:
            sys.exit("stop-usd reached")
        vecs, tokens = [], 0
        for b in range(s, min(len(rows), s + SHARD), 96):
            batch = [r[8][:6000] for r in rows[b:min(b + 96, s + SHARD)]]
            for attempt in range(180):
                try:
                    resp = client.invoke_model(modelId="eu.cohere.embed-v4:0", contentType="application/json", accept="application/json",
                                               body=json.dumps({"texts": batch, "input_type": "search_document",
                                                                "embedding_types": ["int8"], "output_dimension": 1024}))
                    break
                except Exception as e:
                    last = e; print(f"error {type(e).__name__}: {str(e)[:120]}; retry {attempt + 1}/180", flush=True); time.sleep(20)
            else:
                raise last
            tokens += int(resp["ResponseMetadata"]["HTTPHeaders"].get("x-amzn-bedrock-input-token-count", 0))
            vecs.extend(json.loads(resp["body"].read())["embeddings"]["int8"])
        np.save(fp + ".tmp.npy", np.array(vecs, dtype=np.int8)); os.replace(fp + ".tmp.npy", fp)
        with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "embed-gazette", "model": "cohere-embed-v4",
                                "page": f"shard {s // SHARD} ({len(vecs)} passages)", "in": tokens, "out": 0,
                                "cost_usd": round(tokens / 1e6 * PRICE, 6), "latency_s": 0, "stop": "ok"}) + "\n")
        print(f"shard {s // SHARD}: {s + len(vecs)}/{len(rows)}, {tokens} tokens", flush=True)
    V = np.concatenate([np.load(os.path.join(SH, f"{i:05d}.npy"))[:min(SHARD, len(rows) - i * SHARD)] for i in range((len(rows) + SHARD - 1) // SHARD)])
    assert len(V) == len(rows)
    np.save(os.path.join(OUT, "vectors-int8.npy"), V)
    db = os.path.join(OUT, "passages.sqlite")
    if os.path.exists(db):
        os.replace(db, db + ".prev")
    c = sqlite3.connect(db)
    c.execute("create table passage(id integer primary key, file, page int, lang, year, issue, text_source, digits_reliable int, part int, text)")
    c.executemany("insert into passage values (?,?,?,?,?,?,?,?,?,?)", [(i,) + r for i, r in enumerate(rows)])
    c.commit()
    print(f"done: {len(rows)} passages -> vectors-int8.npy {V.shape}")


if __name__ == "__main__":
    main()
