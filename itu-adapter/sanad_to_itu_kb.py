"""AG5 (27 Nov 2026): Sanad's articles in the ITU reference knowledge base, through ITU's OWN code.
The event page asks teams to "use ITU reference code to extract, structure, and ingest data into a vectorized, distributed knowledge
base". ITU's reference repository (github.com/CrashingGuru/ITUAIReadiness, MIT licence) stores chunks in ChromaDB through
server/knowledge/kb.py KnowledgeBase.add_documents(texts, embeddings, metadatas, ids). This script calls that class unchanged:
  - one record per ARTICLE (ITU's own corpus guidance: "Chunk clause-wise for the Acts"), not R1's 256-word windows;
  - R1's seven metadata keys, with R1's conventions (strings): source_file, source_type, country, chunk_index, total_chunks,
    ingested_at, document_category;
  - plus what R1's chunks lack, for legal use: act_id, edition, act_type, number, year, article, title, signed / published (ISO) and
    signed_ord / published_ord (YYYYMMDD integers, so R1's search(where=...) can apply the as-of hard filter), issue, page,
    status_today, twin_act_id, thread_id (shared by the French and Arabic editions), eli_style (an ELI-like path, NOT an official ELI);
  - embeddings: the BASE BGE-M3 vectors (MIT model, no fine-tuning: they do not depend on the licence question of plan AG8), computed
    on Kaggle on 25 Nov for the 173,698 general-text articles (individual measures naming private persons are not included).
Usage (R1 cloned into R1_DIR; packages: chromadb, pydantic-settings, numpy):
  python sanad_to_itu_kb.py export --r1 R1_DIR --out CHROMA_DIR [--types loi,ordonnance] [--limit N]
  python sanad_to_itu_kb.py check  --r1 R1_DIR --out CHROMA_DIR      (R1's own search, filters, as-of filter; prints PASS/FAIL)
"""
import argparse, json, os, re, sqlite3, sys, time

import numpy as np

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
PIPE = os.environ.get("SANAD_PIPE") or os.path.expanduser("~/Desktop/ai4good-uae-hackathon/aws-sandbox-2026-11/ocr-test-2026-11-21")
COLLECTION = "kb_main"


def r1_kb(r1_dir, out):
    sys.path.insert(0, os.path.join(r1_dir, "simulation"))
    from server.knowledge.kb import KnowledgeBase
    return KnowledgeBase(persist_dir=out)


def ordn(d):
    return int(d.replace("-", "")) if d and len(d) == 10 else 0


def export(a):
    sys.path.insert(0, PIPE)
    import legal_graph
    L = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True)
    vd = os.path.join(D, "vectors-bge-m3", "vectors")
    ids = json.load(open(os.path.join(vd, "ids.json")))["ids"]
    V = np.load(os.path.join(vd, "bge-m3.f16.npy"), mmap_mode="r")
    pos = {rid: i for i, rid in enumerate(ids)}
    types = set(a.types.split(",")) if a.types else None
    issue = {f: (iss, pd) for f, iss, pd in L.execute("select file, issue, pub_date from issue")}
    work = {r[0]: r for r in L.execute("select act_id, edition, type_class, number, number_year, date, title, file, page, twin_act_id from work")}
    sup = {r for (r,) in L.execute("select rowid from article_superseded")} if \
        L.execute("select 1 from sqlite_master where name='article_superseded'").fetchone() else set()
    F = sqlite3.connect(f"file:{os.path.join(D, 'articles-fts.sqlite')}?mode=ro", uri=True)
    gen = {int(r) for (r,) in F.execute("select art_rowid from art where individual=0")}
    idn = re.compile(r"(\bNNI\b|N\.N\.I|numéro national d.identi|n° national d.identi|carte d.identité|\bCNI\b|رقم التعريف الوطني|"
                     r"الرقم الوطني للتعريف|بطاقة التعريف|الرقم الوطني)[\s\S]{0,60}?(?<![\d.,])\d{9,16}(?![\d.,]\d)", re.I)
    allrows = L.execute("select rowid, act_id, art_no, page, text from article order by act_id, rowid").fetchall()
    rows = [r for r in allrows if r[0] in pos and r[0] not in sup and r[0] in gen and not idn.search(r[4] or "")]
    no_vec = sum(1 for r in allrows if r[0] not in pos and r[0] not in sup and r[0] in gen
                 and (types is None or r[1].split(":")[1] in types))
    per_act = {}
    for r in rows:
        per_act.setdefault(r[1], []).append(r)
    kb = r1_kb(a.r1, a.out)
    today = time.strftime("%Y-%m-%d")
    st_cache, texts, embs, metas, rids, n = {}, [], [], [], [], 0
    now = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime())
    for act_id, arts in per_act.items():
        w = work.get(act_id)
        if not w or (types and w[2] not in types):
            continue
        _, ed, tc, num, yr, signed, title, f, pg, twin = w
        iss, pub = issue.get(f, (None, None))
        if act_id not in st_cache:
            st_cache[act_id] = legal_graph.status_at(L, act_id, today)["status"]
        for k, (rid, _, art_no, apg, text) in enumerate(arts):
            texts.append(text or "")
            embs.append(np.asarray(V[pos[rid]], dtype=np.float32).tolist())
            metas.append({
                "source_file": f or "", "source_type": "legislation", "country": "Mauritania", "chunk_index": str(k),
                "total_chunks": str(len(arts)), "ingested_at": now, "document_category": "Journal_officiel",
                "act_id": act_id, "edition": ed or "", "act_type": tc or "", "number": str(num or ""), "year": int(yr) if str(yr or "").isdigit() else 0,
                "article": str(art_no or ""), "title": (title or "")[:300], "signed": signed or "", "signed_ord": ordn(signed),
                "published": pub or "", "published_ord": ordn(pub), "issue": str(iss or ""), "page": int(apg or pg or 0),
                "status_today": st_cache[act_id], "status_date": today, "twin_act_id": twin or "",
                "thread_id": f"{tc}:{num}-{yr}", "eli_style": f"/eli/mr/{tc}/{yr}/{num}/art_{art_no}/{ed}",
                "sanad_rowid": int(rid)})
            rids.append(f"sanad-{rid}")
            if len(texts) >= 2000:
                kb.add_documents(texts, embs, metas, ids=rids); n += len(texts); texts, embs, metas, rids = [], [], [], []
                print(f"{n} articles", flush=True)
            if a.limit and n + len(texts) >= a.limit:
                break
        if a.limit and n + len(texts) >= a.limit:
            break
    if texts:
        kb.add_documents(texts, embs, metas, ids=rids); n += len(texts)
    manifest = {"collection": COLLECTION, "articles": n, "acts": len({m for m in st_cache}), "types": sorted(types) if types else "all",
                "embeddings": "BAAI/bge-m3 base (MIT), 1024 d, cosine; vectors-bge-m3/vectors (Kaggle T4: 25 Nov 2026 + rows added since, 1 Dec 2026, same method)",
                "live_rows_only": True, "superseded_rows_skipped": len(sup & set(pos)), "general_rows_without_base_vector_skipped": no_vec,
                "r1_repo": "https://github.com/CrashingGuru/ITUAIReadiness (MIT)", "created_utc": now,
                "r1_keys": ["source_file", "source_type", "country", "chunk_index", "total_chunks", "ingested_at", "document_category"]}
    json.dump(manifest, open(os.path.join(a.out, "sanad-manifest.json"), "w"), indent=1)
    print(json.dumps(manifest, indent=1))


def check(a):
    kb = r1_kb(a.r1, a.out)
    col = kb.main
    fails = []

    def ok(c, what):
        print(("PASS " if c else "FAIL ") + what); fails.append(what) if not c else None
    n = col.count()
    ok(n > 0, f"R1 collection kb_main holds {n} records")
    got = col.get(where={"act_id": "fr:loi:20-2017"}, include=["metadatas", "embeddings"], limit=200)
    ok(len(got["ids"]) > 50, f"law 2017-020 (French) is in the export with its articles: {len(got['ids'])}")
    m = dict(zip(got["ids"], got["metadatas"]))
    keys = {"source_file", "source_type", "country", "chunk_index", "total_chunks", "ingested_at", "document_category"}
    ok(all(keys <= set(x) for x in m.values()), "every record carries R1's seven metadata keys")
    i18 = next((k for k, x in m.items() if x["article"] == "18"), None)
    if i18:
        q = got["embeddings"][got["ids"].index(i18)]
        r = kb.search(query_embedding=list(q), n_results=3)
        ok(r["ids"][0][0] == i18, f"R1 search(): the vector of art. 18 finds art. 18 first ({r['ids'][0][:3]})")
        r = kb.search_by_country(query_embedding=list(q), country="Mauritania", n_results=3)
        ok(r["ids"][0][0] == i18, "R1 search_by_country('Mauritania') works on the export")
        r = kb.search(query_embedding=list(q), n_results=5, where={"published_ord": {"$lte": 20150101}})
        ok(all(x["published_ord"] <= 20150101 for x in r["metadatas"][0]) and i18 not in r["ids"][0],
           "as-of filter through R1 search(where=published_ord <= 2015-01-01) excludes law 2017-020")
        r = kb.search(query_embedding=list(q), n_results=5, where={"$and": [{"edition": "ar"}, {"status_today": {"$ne": "repealed"}}]})
        ok(all(x["edition"] == "ar" and x["status_today"] != "repealed" for x in r["metadatas"][0]), "edition + status filters (Arabic, not repealed)")
    print(f"\n{'ALL PASS' if not fails else str(len(fails)) + ' FAILED'}")
    return 1 if fails else 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["export", "check"]); ap.add_argument("--r1", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--types", default=""); ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    sys.exit(export(a) if a.cmd == "export" else check(a))
