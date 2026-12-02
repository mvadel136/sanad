"""The meaning map for the "How the AI works" page (27 Nov 2026, plan step C9). Free, offline, no AI call.
Each dot = one article that the meaning search can find (182,356 vectors of the fine-tuned BGE-M3 model, 1,024 numbers each). Articles
with close meanings are close on the map. Method: PCA to 50 dimensions (streamed in chunks: the PC has ~3 GB free), then UMAP to 2
dimensions (cosine, 15 neighbours). 2D distance is only an approximation of the real 1,024-dimension closeness the search uses.
Output (web/data/):
  meaning-map.bin   little-endian: N x [x uint16, y uint16] then N x domain uint8 then N x type uint8 then N x act index uint32,
                    N x article number uint16 (0 = none)
  meaning-map.json  {n, domains:[ids], types:[ids], acts:[act_id…], labels:[{domain, x, y}], method, generated}
Usage: env -u VIRTUAL_ENV uv run --isolated --no-project -q --with umap-learn --with numpy python server/build_meaning_map.py
"""
import collections, json, os, sqlite3, struct, sys, time

import numpy as np

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "data")
TYPES = ["loi", "ordonnance", "décret", "arrêté", "décision", "délibération", "circulaire", "other"]



def live_articles(con):
    if con.execute("select 1 from main.sqlite_master where name='article_superseded'").fetchone():
        con.execute("create temp view if not exists article as select rowid as rowid, act_id, art_no, label, page, text from main.article "
                    "where rowid not in (select rowid from main.article_superseded)")
    return con

def place_labels(Q, dom_b, doms, g=48):
    """One label per domain on its DENSEST spot (the grid cell with the most of its articles, where it is also the majority), not the
    median: a domain spread over several regions had its median in the empty middle (27 Nov preview)."""
    cx = np.minimum((Q[:, 0].astype(np.int64) * g) // 65536, g - 1); cy = np.minimum((Q[:, 1].astype(np.int64) * g) // 65536, g - 1)
    cell = cx * g + cy
    tot = np.bincount(cell, minlength=g * g)
    labels, used = [], set()
    for i, d in enumerate(doms):
        m = dom_b == i
        if m.sum() < 200:
            continue
        cnt = np.bincount(cell[m], minlength=g * g).reshape(g, g).astype(float)
        T = tot.reshape(g, g).astype(float)
        box = lambda A_: sum(np.roll(np.roll(A_, i, 0), j, 1) for i in (-1, 0, 1) for j in (-1, 0, 1))
        cs, ts = box(cnt), box(T)
        share = np.where(ts > 0, cs / np.maximum(ts, 1), 0)
        score = (cs * (share >= 0.4) + 1e-3 * cs).ravel()
        for c in np.argsort(score)[::-1]:
            if int(c) not in used:
                used.add(int(c)); break
        x = int((c // g + 0.5) * 65536 / g); y = int((c % g + 0.5) * 65536 / g)
        labels.append({"domain": d, "x": min(x, 65535), "y": min(y, 65535), "n": int(m.sum())})
    return labels


def domains_only():
    """--domains-only (27 Nov): rewrite only the domain byte of each point from categories.sqlite (positions, types and acts unchanged), e.g.
    after the categories are rebuilt (D13 corrected the main domain of ~550 acts). No PCA/UMAP run."""
    p = os.path.join(WEB, "meaning-map.bin"); meta = json.load(open(os.path.join(WEB, "meaning-map.json")))
    n = meta["n"]; doms = meta["domains"]; acts = meta["acts"]
    raw = bytearray(open(p, "rb").read())
    off_dom = 4 * n
    act_b = np.frombuffer(bytes(raw[6 * n:10 * n]), dtype="<u4")
    C = sqlite3.connect(f"file:{os.path.join(D, 'categories.sqlite')}?mode=ro", uri=True)
    dmain = dict(C.execute("select act_id, domain from act_domain where main=1"))
    new = np.array([doms.index(dmain[acts[i]]) if dmain.get(acts[i]) in doms else 255 for i in act_b], dtype=np.uint8)
    old = np.frombuffer(bytes(raw[off_dom:off_dom + n]), dtype=np.uint8)
    raw[off_dom:off_dom + n] = new.tobytes()
    open(p, "wb").write(raw)
    Q = np.frombuffer(bytes(raw[:4 * n]), dtype="<u2").reshape(n, 2)
    meta["labels"] = place_labels(Q, new, doms)
    json.dump(meta, open(os.path.join(WEB, "meaning-map.json"), "w"), ensure_ascii=False)
    print(f"domain bytes rewritten: {int((old != new).sum())} of {n} points changed colour; {len(meta['labels'])} labels recomputed")


def main():
    if "--domains-only" in sys.argv:
        return domains_only()
    t0 = time.time()
    V = np.load(os.path.join(D, "vectors-bge-m3-ft", "vectors", "bge-m3.f16.npy"), mmap_mode="r")
    meta = json.load(open(os.path.join(D, "vectors-bge-m3-ft", "vectors", "ids.json")))
    keys = meta["keys"]
    N, dim = V.shape
    assert len(keys) == N, (len(keys), N)
    keep = np.concatenate([np.any(np.asarray(V[i:i + 20000]) != 0, axis=1) for i in range(0, N, 20000)])
    idx = np.flatnonzero(keep); n = len(idx); keys = [keys[i] for i in idx]
    rows = lambda i: np.asarray(V[idx[i:i + 20000]], dtype=np.float64)
    print(f"vectors {N}: {n} mapped, {N - n} zero (superseded) left out", flush=True)
    mean = np.zeros(dim); cov = np.zeros((dim, dim))
    for i in range(0, n, 20000):
        X = rows(i); mean += X.sum(0)
    mean /= n
    for i in range(0, n, 20000):
        X = rows(i) - mean; cov += X.T @ X
    cov /= n - 1
    w, U = np.linalg.eigh(cov)
    P = U[:, np.argsort(w)[::-1][:50]]
    Z = np.empty((n, 50), dtype=np.float32)
    for i in range(0, n, 20000):
        Z[i:i + 20000] = ((rows(i) - mean) @ P).astype(np.float32)
    expl = float(np.sort(w)[::-1][:50].sum() / w.sum())
    print(f"PCA 1024 -> 50: {expl:.1%} of the variance kept ({time.time()-t0:.0f} s)", flush=True)
    import umap
    Y = umap.UMAP(n_neighbors=15, min_dist=0.08, metric="cosine", random_state=42, low_memory=True, verbose=False).fit_transform(Z)
    print(f"UMAP done ({time.time()-t0:.0f} s)", flush=True)
    lo, hi = Y.min(0), Y.max(0)
    Q = np.round((Y - lo) / (hi - lo) * 65535).astype(np.uint16)
    C = sqlite3.connect(f"file:{os.path.join(D, 'categories.sqlite')}?mode=ro", uri=True)
    L = live_articles(sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True))
    doms = [r[0] for r in C.execute("select id from domain order by ord")]
    dmain = dict(C.execute("select act_id, domain from act_domain where main=1"))
    tcl = dict(L.execute("select act_id, type_class from work"))
    acts = sorted({k[0] for k in keys})
    aidx = {a: i for i, a in enumerate(acts)}
    dom_b = np.array([doms.index(dmain[k[0]]) if dmain.get(k[0]) in doms else 255 for k in keys], dtype=np.uint8)
    typ_b = np.array([TYPES.index(tcl.get(k[0])) if tcl.get(k[0]) in TYPES else TYPES.index("other") for k in keys], dtype=np.uint8)
    act_b = np.array([aidx[k[0]] for k in keys], dtype=np.uint32)
    art_b = np.array([min(int(k[1]), 65535) if str(k[1]).isdigit() else 0 for k in keys], dtype=np.uint16)
    os.makedirs(WEB, exist_ok=True)
    with open(os.path.join(WEB, "meaning-map.bin"), "wb") as f:
        f.write(Q.astype("<u2").tobytes()); f.write(dom_b.tobytes()); f.write(typ_b.tobytes())
        f.write(act_b.astype("<u4").tobytes()); f.write(art_b.astype("<u2").tobytes())
    labels = place_labels(Q, dom_b, doms)
    json.dump({"n": int(n), "vectors_total": int(N), "zero_vectors_not_mapped": int(N - n), "domains": doms, "types": TYPES, "acts": acts, "labels": labels,
               "layout": "x,y uint16 pairs (N); domain uint8 (N, 255 = none); type uint8 (N); act index uint32 (N); article number uint16 (N)",
               "method": f"fine-tuned BGE-M3 vectors (1,024 dims) -> PCA 50 dims ({expl:.0%} of variance) -> UMAP 2D (cosine, 15 neighbours, "
                         "seed 42). Close dots = close meanings; 2D distance is approximate: the search uses all 1,024 dimensions.",
               "generated": time.strftime("%Y-%m-%d")}, open(os.path.join(WEB, "meaning-map.json"), "w"), ensure_ascii=False)
    sz = os.path.getsize(os.path.join(WEB, "meaning-map.bin")) + os.path.getsize(os.path.join(WEB, "meaning-map.json"))
    print(f"written web/data/meaning-map.bin + .json: {n} points, {sz/1e6:.1f} MB, {collections.Counter(dom_b.tolist()).most_common(3)} ({time.time()-t0:.0f} s)")


if __name__ == "__main__":
    main()
