"""Build sources.sqlite: the public legal sources collected on 24 Nov (Constitutional Council, Supreme Court, Prime Minister's
communiqués and texts, Presidency constitutions, Cour des comptes, ARMP, Finance ministry), kept SEPARATE from the Gazette.
Text per page, best available:
  - html-text (communiqués, decision posts, headnotes): the saved text file;
  - digital-clean PDFs: pdftotext, page by page;
  - scans / damaged text: the GPT-6.2 Sol OCR of 24 Nov (runs/tiers/gpt-6.2-sol/src-<source>-<sha10>-p<N>.json) if it exists,
    otherwise the document is listed but its pages are not searchable (text_source = 'missing').
Duplicates (same sha256) are skipped. Word index = same normalisation as the Gazette (textnorm.tokens).
Usage: uv run -q --with snowballstemmer python build_sources.py
"""
import csv, json, os, re, sqlite3, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from textnorm import tokens

C = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/09-sources-gouvernementales/collected")
OUT = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte/sources.sqlite")
OCR = os.path.join(HERE, "runs", "tiers", "gpt-6.2-sol")


def ocr_text(source, sha, page):
    fp = os.path.join(OCR, f"src-{source.split('.')[0]}-{sha[:10]}-p{page}.json")
    if not os.path.exists(fp):
        return None
    r = json.load(open(fp)).get("response") or {}
    try:
        return "".join(b.get("text", "") for b in r["output"]["message"]["content"])
    except (KeyError, TypeError):
        return None


def pdf_pages(path, n):
    out = []
    for p in range(1, n + 1):
        t = subprocess.run(["pdftotext", "-f", str(p), "-l", str(p), "-enc", "UTF-8", path, "-"], capture_output=True, text=True).stdout
        out.append(t)
    return out


def main():
    if os.path.exists(OUT):
        os.replace(OUT, OUT + ".prev")
    db = sqlite3.connect(OUT)
    db.executescript("""
create table doc(doc_id integer primary key, source, type, lang, date, title, url, local_path, sha256, pages int, searchable_pages int, text_class);
create table page(doc_id int, page int, text_source, text);
create virtual table spage using fts5(toks, doc_id UNINDEXED, page UNINDEXED);
""")
    seen, stats = set(), {}
    for r in csv.DictReader(open(os.path.join(C, "MANIFEST.csv"))):
        if r["duplicate_of"] or r["text_class"] == "metadata" or r["sha256"] in seen:
            continue
        seen.add(r["sha256"])
        path = r["local_path"] if os.path.isabs(r["local_path"]) else os.path.join(C, r["local_path"])
        n = int(float(r["pages"] or 0)) or 1
        texts = []
        if r["text_class"].startswith("html-text"):
            t = open(path, encoding="utf-8", errors="replace").read() if os.path.exists(path) and not path.endswith(".pdf") else ""
            texts = [("html", t)]
        elif path.endswith(".pdf") and os.path.exists(path):
            raw = pdf_pages(path, n) if r["text_class"] == "digital-clean" else [""] * n
            for i in range(n):
                o = ocr_text(r["source"], r["sha256"], i + 1)
                if o and len(o.strip()) > 20:
                    texts.append(("gpt-6.2-sol", o))
                elif r["text_class"] == "digital-clean" and len(raw[i].strip()) > 20:
                    texts.append(("pdf_native", raw[i]))
                else:
                    texts.append(("missing", ""))
        cur = db.execute("insert into doc(source, type, lang, date, title, url, local_path, sha256, pages, text_class) values (?,?,?,?,?,?,?,?,?,?)",
                         (r["source"], r["type"], r["language"], r["date"], r["title"], r["url"], r["local_path"], r["sha256"], len(texts), r["text_class"]))
        did = cur.lastrowid; ok = 0
        for i, (src, t) in enumerate(texts, 1):
            db.execute("insert into page values (?,?,?,?)", (did, i, src, t))
            if src != "missing" and t.strip():
                db.execute("insert into spage values (?,?,?)", (" ".join(tokens(t)), did, i)); ok += 1
        db.execute("update doc set searchable_pages=? where doc_id=?", (ok, did))
        k = (r["source"], r["type"]); s = stats.setdefault(k, [0, 0, 0]); s[0] += 1; s[1] += len(texts); s[2] += ok
    db.commit()
    for k, (d, p, ok) in sorted(stats.items()):
        print(f"{k[0]:28s} {k[1]:14s} docs {d:4d} pages {p:5d} searchable {ok:5d}")
    print("total docs", sum(v[0] for v in stats.values()), "pages", sum(v[1] for v in stats.values()), "searchable", sum(v[2] for v in stats.values()))


if __name__ == "__main__":
    main()
