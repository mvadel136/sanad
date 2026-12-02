"""Detector 1 -- near-duplicate / copied articles.
MinHash-LSH (256 perm, Jaccard>=0.9) over word-5-shingles of RAW article text (case/punctuation kept)
UNION high BGE-M3 cosine (>=0.92, blockwise upper-triangle, mmap f16, per-node top-k cap) for CROSS-ACT pairs.
EXCLUDE FR/AR twins (work.twin_act_id) and same-act pairs. Near-dup CONFIRMED on TEXT (exact Jaccard), not embeddings alone.
Grounding: RESEARCH-CROSS-ARTICLE sec.2 + 'Methods we should adopt' (HukukBERT 256perm/0.90; MinHash UNION BGE-M3; keep case/punct).

Run:  nice -n 15 uv run --no-project --with datasketch python ca1_near_dup.py
"""
import os, json, time, re, collections, numpy as np
import ca_common as C

MIN_LEN = 200
SHINGLE_K = 5
NUM_PERM = 256
LSH_THR = 0.90
COS_THR = 0.92
TOPK = 12
BLOCK = 2000
JACC_CONFIRM = 0.90
os.environ.setdefault("OMP_NUM_THREADS", "3"); os.environ.setdefault("OPENBLAS_NUM_THREADS", "3")

BOILER = re.compile(r"(sera (?:publi|enregistr)|publié au journal officiel|exécuté comme loi|ampliation|"
                    r"ينشر (?:هذا|في) |الجريدة الرسمية)", re.I)


def boiler_flag(text):
    t = text or ""
    return bool(BOILER.search(t)) and len(t) < 400


def log(*a):
    print(f"[{time.strftime('%H:%M:%S')}]", *a, flush=True)


def main():
    t0 = time.time()
    meta, twin = C.load_work_meta()
    status = C.load_act_status()

    log("loading articles len>=", MIN_LEN)
    arts = C.load_articles(min_len=MIN_LEN)
    rids = list(arts.keys())
    log("articles:", len(rids))
    shingles = {r: C.word_shingles(arts[r]["text"], SHINGLE_K) for r in rids}

    from datasketch import MinHash, MinHashLSH
    log("building MinHash (256 perm) ...")
    lsh = MinHashLSH(threshold=LSH_THR, num_perm=NUM_PERM)
    mh = {}
    for n, r in enumerate(rids):
        m = MinHash(num_perm=NUM_PERM)
        m.update_batch([sh.encode("utf-8") for sh in shingles[r]]) if shingles[r] else None
        mh[r] = m
        lsh.insert(str(r), m)
        if n and n % 30000 == 0:
            log("  minhash", n)
    log("querying LSH ...")
    mh_conf = {}
    seen = set()
    for r in rids:
        a = arts[r]["act_id"]
        for s in lsh.query(mh[r]):
            s = int(s)
            if s == r:
                continue
            key = frozenset((r, s))
            if key in seen:
                continue
            seen.add(key)
            b = arts[s]["act_id"]
            if a == b or C.is_twin(a, b, twin):
                continue
            j = C.jaccard(shingles[r], shingles[s])
            if j >= JACC_CONFIRM:
                mh_conf[key] = j
    log("minhash confirmed Jaccard>=.9 pairs:", len(mh_conf))
    del mh, lsh, seen

    log("loading vector ids.json")
    vids = json.load(open(C.VIDS))["ids"]
    pos_rid = np.asarray(vids, dtype=np.int64)
    actid_of = np.empty(len(vids), dtype=object)
    keep = np.zeros(len(vids), dtype=bool)
    for i, rid in enumerate(vids):
        d = arts.get(rid)
        if d is not None:
            actid_of[i] = d["act_id"]; keep[i] = True
    log("vectors:", len(vids), "kept(len>=%d):" % MIN_LEN, int(keep.sum()))
    V = np.load(C.VEC, mmap_mode="r")
    N = V.shape[0]
    nb = (N + BLOCK - 1) // BLOCK
    PI, PJ, PV = [], [], []
    for bi in range(nb):
        i0, i1 = bi * BLOCK, min((bi + 1) * BLOCK, N)
        Q = np.asarray(V[i0:i1], dtype=np.float32)
        for bj in range(bi, nb):
            j0, j1 = bj * BLOCK, min((bj + 1) * BLOCK, N)
            K = Q if bj == bi else np.asarray(V[j0:j1], dtype=np.float32)
            S = Q @ K.T
            if bi == bj:
                li, lj = np.triu_indices(S.shape[0], k=1)
                vv = S[li, lj]
                m = vv >= COS_THR
                li, lj, vv = li[m], lj[m], vv[m]
            else:
                li, lj = np.nonzero(S >= COS_THR)
                vv = S[li, lj]
            if li.size:
                PI.append((i0 + li).astype(np.int64)); PJ.append((j0 + lj).astype(np.int64)); PV.append(vv.astype(np.float32))
            del S
        if bi % 10 == 0:
            tot = sum(x.size for x in PV)
            log("  emb query-block", bi, "/", nb, "raw pairs", tot)
    gi = np.concatenate(PI) if PI else np.empty(0, np.int64)
    gj = np.concatenate(PJ) if PJ else np.empty(0, np.int64)
    gv = np.concatenate(PV) if PV else np.empty(0, np.float32)
    del PI, PJ, PV
    log("raw embedding pairs >=%.2f (before filters/cap):" % COS_THR, gi.size)

    emb_pairs = {}
    deg = collections.Counter()
    order = np.argsort(-gv)
    for idx in order:
        p, q = int(gi[idx]), int(gj[idx])
        if not (keep[p] and keep[q]):
            continue
        a_id, b_id = actid_of[p], actid_of[q]
        if a_id == b_id or C.is_twin(a_id, b_id, twin):
            continue
        ra, rb = int(pos_rid[p]), int(pos_rid[q])
        if deg[ra] >= TOPK and deg[rb] >= TOPK:
            continue
        key = frozenset((ra, rb))
        if key not in emb_pairs:
            emb_pairs[key] = float(gv[idx]); deg[ra] += 1; deg[rb] += 1
    saturated = {r for r, d in deg.items() if d >= TOPK}
    log("embedding pairs after filter+cap:", len(emb_pairs), "saturated rows:", len(saturated))
    del gi, gj, gv

    keys = set(mh_conf) | set(emb_pairs)
    outp = f"{C.OUT}/near-duplicate-candidates.jsonl"
    nw = 0
    with open(outp, "w") as f:
        for key in keys:
            r, s = sorted(key)
            da, db = arts.get(r), arts.get(s)
            if da is None or db is None:
                continue
            ta, tb = da["text"], db["text"]
            jac = C.jaccard(shingles[r], shingles[s])
            cos = emb_pairs.get(key)
            src = "both" if (key in mh_conf and key in emb_pairs) else ("minhash" if key in mh_conf else "embedding")
            ma, mb = meta.get(da["act_id"], {}), meta.get(db["act_id"], {})
            rec = {
                "detector": "near_duplicate", "source": src, "pair_id": f"{r}__{s}",
                "a": {"rowid": r, "act_id": da["act_id"], "art_no": da["art_no"], "label": da["label"],
                      "type_class": ma.get("type_class"), "date": ma.get("date"), "rank": C.rank_of(ma.get("type_class")),
                      "status": (status.get(da["act_id"]) or (None,))[0], "len": len(ta), "text": C.clip(ta, 800)},
                "b": {"rowid": s, "act_id": db["act_id"], "art_no": db["art_no"], "label": db["label"],
                      "type_class": mb.get("type_class"), "date": mb.get("date"), "rank": C.rank_of(mb.get("type_class")),
                      "status": (status.get(db["act_id"]) or (None,))[0], "len": len(tb), "text": C.clip(tb, 800)},
                "scores": {"text_jaccard": round(jac, 4), "bge_m3_cosine": (round(cos, 4) if cos is not None else None)},
                "flags": {"boilerplate_like": boiler_flag(ta) or boiler_flag(tb),
                          "saturated_row": (r in saturated or s in saturated),
                          "cross_lingual": ma.get("edition") != mb.get("edition")},
                "judge_task": "Are these two provisions a copied/near-identical substantive rule (not coincidental shared boilerplate)? If copied, note which is source (earlier date) and whether wording diverges materially.",
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            nw += 1
    by_src = collections.Counter("both" if (k in mh_conf and k in emb_pairs) else ("minhash" if k in mh_conf else "embedding") for k in keys)
    log("WROTE", nw, "->", outp, "in", round(time.time() - t0), "s  by_source:", dict(by_src))


if __name__ == "__main__":
    main()
