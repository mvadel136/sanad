"""Export the GPT-6.2 Sol readings of whole issues (variants 'whole' and 'prod') as usable text. No AWS call.
Usage: python -I export_text.py
Outputs:
  outputs/text/<issue>.txt                       one file per issue, pages separated by '=== page N ==='
  outputs/gazette-ocr-gpt-6.2-sol.tsv.gz         one line per page: path, page, engine, file, lang, year, text (newlines as ' ⏎ ')
                                                 same idea as the LexMR page export, ready to index or to load into LexCivis
  outputs/text/INDEX.md                          issues, pages, characters
"""
import collections, glob, gzip, json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs", "text"); os.makedirs(OUT, exist_ok=True)
pages = collections.defaultdict(dict)
for v in ("whole", "prod", "prio"):
    for f in glob.glob(os.path.join(HERE, "runs", v, "gpt-6.2-sol", "*.json")):
        r = json.load(open(f)); pg = r["page"]
        t = "".join(b.get("text", "") for b in r["response"]["output"]["message"]["content"])
        pages[pg["path"]][pg["page"]] = (t, r["response"].get("stopReason"))
rows = []
with gzip.open(os.path.join(HERE, "outputs", "gazette-ocr-gpt-6.2-sol.tsv.gz"), "wt", encoding="utf-8") as g:
    g.write("#path\tpage\tengine\tfile\tlang\tyear\tstop\ttext\n")
    for path in sorted(pages):
        fn = os.path.basename(path); lang = "ar" if fn.endswith("-ar.pdf") else "fr"
        m = re.search(r"-(\d{4})-", fn); year = m.group(1) if m else ""
        with open(os.path.join(OUT, fn[:-4] + ".txt"), "w", encoding="utf-8") as f:
            for p in sorted(pages[path]):
                t, stop = pages[path][p]
                f.write(f"=== page {p} ===\n{t}\n\n")
                g.write(f"{path}\t{p}\tgpt-6.2-sol\t{fn}\t{lang}\t{year}\t{stop}\t" + t.replace("\t", " ").replace("\n", " ⏎ ") + "\n")
        rows.append((year, fn, lang, len(pages[path]), sum(len(x[0]) for x in pages[path].values())))
with open(os.path.join(OUT, "INDEX.md"), "w") as f:
    f.write("| year | issue | lang | pages | characters |\n|---|---|---|---|---|\n")
    for r in sorted(rows):
        f.write(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} |\n")
print(f"{len(rows)} issues, {sum(r[3] for r in rows)} pages, {sum(r[4] for r in rows)} characters")
