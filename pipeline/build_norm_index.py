"""Normalised word index of every Gazette page (textnorm.py: Arabic light stemming, French Snowball). Offline, free.
Output: 08-journal-officiel-texte/search-norm.sqlite, FTS5 table pages_norm(norm, file, page).
Usage: uv run -q --with snowballstemmer python build_norm_index.py
"""
import os, sqlite3, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from textnorm import norm_text
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
t = time.time()
g = sqlite3.connect(f"file:{os.path.join(D, 'gazette.sqlite')}?mode=ro", uri=True)
db = os.path.join(D, "search-norm.sqlite")
if os.path.exists(db):
    os.replace(db, db + ".prev")
c = sqlite3.connect(db)
c.execute("create virtual table pages_norm using fts5(norm, file unindexed, page unindexed, tokenize='unicode61 remove_diacritics 2')")
c.executemany("insert into pages_norm values (?,?,?)", ((norm_text(x or ""), f, p) for f, p, x in g.execute("select file, page, text from page")))
c.commit(); print(c.execute("select count(*) from pages_norm").fetchone()[0], "pages indexed in", round(time.time() - t), "s")
