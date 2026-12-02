"""Live articles only (OCR adoption, 30 Nov 2026). Rows of legal_graph.article are never deleted: a newer reading of an act APPENDS its
articles and lists the previous rows in article_superseded (rowid == meaning-search vector id stays true). A reader calls
live_articles(con) once on its READ-ONLY connection: a TEMP VIEW named `article` then shadows main.article for that connection only
(rowid kept, index art_a still used), so every existing query sees live rows only. No-op when the table does not exist (data before the
adoption). Writers (fix_articles, recover_twins*, df1_constitution, ocr_adopt) and vector-key computations keep using main.article."""


def live_articles(con):
    if con.execute("select 1 from main.sqlite_master where name='article_superseded'").fetchone():
        con.execute("create temp view if not exists article as select rowid as rowid, act_id, art_no, label, page, text from main.article "
                    "where rowid not in (select rowid from main.article_superseded)")
    return con
