"""D5 check: staging legal_graph vs live. Articles must be identical (rowid, act, number, page, text hash): the BGE-M3 vectors, the
article index and the app address articles by rowid. Only act_text may change (shorter where it ran into the next acts); events may
change only where they came from act_text mentions. Usage: python3 compare_lg.py STAGING.sqlite
"""
import collections, hashlib, os, sqlite3, sys
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
A = sqlite3.connect(f"file:{D}/legal_graph.sqlite?mode=ro", uri=True); B = sqlite3.connect(f"file:{sys.argv[1]}?mode=ro", uri=True)
def arts(c):
    h = hashlib.sha256(); n = 0
    for r in c.execute("select rowid, act_id, art_no, page, text from article order by rowid"):
        h.update(repr(r).encode()); n += 1
    return n, h.hexdigest()[:16]
print("articles live", arts(A), "staging", arts(B))
for name, c in (("live", A), ("staging", B)):
    art = dict(c.execute("select act_id, sum(length(text)) from article group by act_id")); o2 = o5 = 0; tot = 0
    for aid, n in c.execute("select act_id, n_chars from act_text"):
        a = art.get(aid) or 0; tot += n
        if a and n > 3000 and n / a > 2: o2 += 1
        if a and n > 3000 and n / a > 5: o5 += 1
    ev = collections.Counter((k, m) for k, m in c.execute("select kind, method from event where kind != 'publication'"))
    print(f"{name}: act_text chars {tot:,}; > 2x articles {o2}; > 5x {o5}; events {sum(ev.values())} {dict(ev)}")
print("tables live", [r[0] for r in A.execute("select name from sqlite_master where type='table'")], "staging", [r[0] for r in B.execute("select name from sqlite_master where type='table'")])
