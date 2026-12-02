"""DF1 (30 Nov 2026), Arabic consolidated Constitution: repair the text layer of Constitution_A.pdf (free, local, no model call).
Why: the SGG PDF (June 2023 edition, byte-identical to https://primature.gov.mr/sites/default/files/2023-06/laconstitution_consolid%C3%A9e_ar.pdf)
has a broken font map: its own text layer drops or swaps letters (ن, ذ, ص, ث, final ت: "الوط ية" = الوطنية, "إما" = إذا, "إرريقي" = إفريقي),
so gazette.sqlite holds that broken text for 22 of its 24 pages. A local OCR (tesseract 5, tessdata_best "ara", 300 dpi, --psm 6) reads the
letters right but sometimes drops a line or splits a word. Merge, line by line: each text-layer line (the layer never drops a line) is matched
to its OCR line (similarity of the letters, spaces removed); the version with more letters in known words (OCR on a tie) (words of 3+ letters seen >= 5 times in the Arabic articles
of legal_graph.sqlite) is kept. Pages already re-read by a model in the page store (text_source not pdf_native_ar) are kept as they are.
Output: df1-constitution-ar-text.json (pages -> text, with per-line provenance counts), read by df1_constitution_2026_11_30.py.
Usage: ~/venvs/general/bin/python -I df1_ar_merge.py <ocr dir with p1.txt..p24.txt> [out.json]
"""
import collections, difflib, json, os, re, sqlite3, sys

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
HERE = os.path.dirname(os.path.abspath(__file__))
TASH = re.compile("[ً-ْـ]")
WORD = re.compile(r"[ء-ي]+")
DG = re.compile(r"[0-9٠-٩۰-۹]+")
DIGT = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
BIDI = re.compile("[‎‏‪-‮]")


def key(s):
    return re.sub(r"[^ء-ي0-9]", "", TASH.sub("", s))


def main():
    ocr_dir = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, "df1-constitution-ar-text.json")
    L = sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True)
    freq = collections.Counter()
    for (t,) in L.execute("select text from article where act_id like 'ar:%'"):
        freq.update(WORD.findall(TASH.sub("", t or "")))
    known = {w for w, n in freq.items() if n >= 5 and len(w) >= 3}
    del freq

    def score(s):
        ws = WORD.findall(TASH.sub("", s))
        n = sum(len(w) for w in ws)
        return sum(len(w) for w in ws if w in known) / n if n else 0.0
    G = sqlite3.connect(f"file:{os.path.join(D, 'gazette.sqlite')}?mode=ro", uri=True)
    pages, st = {}, collections.Counter()
    for p, src, text in G.execute("select page, text_source, text from page where file='Constitution_A.pdf' order by page"):
        if src != "pdf_native_ar":
            pages[p] = text; st["pages_kept_model_ocr"] += 1; continue
        ocr = [l.strip() for l in open(os.path.join(ocr_dir, f"p{p}.txt"), encoding="utf-8").read().split("\n") if l.strip()]
        okeys = [key(o) for o in ocr]
        res, j0 = [], 0
        for i, l in enumerate(text.split("\n")):
            if not l.strip():
                res.append(l); continue
            st["lines"] += 1
            k = key(l)
            if len(k) < 3 or re.fullmatch(r"[ــ_\-–\s]+", l):
                res.append(l); st["kept_short"] += 1; continue
            cand = range(j0, min(len(ocr), j0 + 6))
            best = max(cand, key=lambda j: difflib.SequenceMatcher(None, k, okeys[j], autojunk=False).ratio(), default=None)
            r = difflib.SequenceMatcher(None, k, okeys[best], autojunk=False).ratio() if best is not None else 0
            if r < 0.75 or abs(len(okeys[best]) - len(k)) > 0.35 * max(len(k), 1) + 3:
                res.append(l); st["kept_no_ocr_match"] += 1; continue
            j0 = best + 1
            o = BIDI.sub("", ocr[best])
            lg, og = [g.translate(DIGT) for g in DG.findall(l)], [g.translate(DIGT) for g in DG.findall(o)]
            if lg != og:
                st["digits_differ"] += 1
                if len(lg) != len(og):
                    res.append(l); st["layer_line_digits"] += 1; continue
                it = iter(lg); o = DG.sub(lambda m: next(it), o)
            if score(o) >= score(l):
                res.append(o); st["ocr_line"] += 1
            else:
                res.append(l); st["layer_line"] += 1
        pages[p] = "\n".join(res)
    before = sum(score(t) for (t,) in G.execute("select text from page where file='Constitution_A.pdf'")) / len(pages)
    after = sum(score(t) for t in pages.values()) / len(pages)
    meta = {"file": "Constitution_A.pdf", "sha256": "24c88e9403ae5cea7d49fcb9252ec9ce8ab4628cce7e0039772cfd97ed8dfce6",
            "official_url": "https://primature.gov.mr/sites/default/files/2023-06/laconstitution_consolid%C3%A9e_ar.pdf",
            "url_read": "2026-11-30 (same SHA-256 as the corpus file)",
            "method": "text layer + tesseract 5.5.3 tessdata_best ara (300 dpi, psm 6), in-order line alignment, more letters in known words wins (OCR on a tie), digits always from the layer",
            "stats": dict(st), "known_word_share_before": round(before, 4), "known_word_share_after": round(after, 4),
            "pages": {str(p): t for p, t in sorted(pages.items())}}
    json.dump(meta, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=0)
    print(json.dumps({k: v for k, v in meta.items() if k != "pages"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
