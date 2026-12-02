"""Score the saved transcriptions. No AWS call.
Usage: uv run --with rapidfuzz python score.py [variant ...]   -> results/scores-<variant>.tsv and results/summary.md

Truth used (never model output):
- Arabic exact_truth / T3c pages: LexMR v2 **verified** digit tokens (inputs/truth-tokens.json, read from the LexMR database)
  for numbers; the PDF text layer (pdf_native_ar) for words, letters normalised (the text layer splits lam-alef and its
  digits are corrupted, so digits are removed and alef forms dropped before comparing words).
- French exact_truth pages: the PDF text layer (pdf_native) for words and numbers (LexMR measured the modern FR layer
  as almost always right).
- Scans (T4-T6): no truth; agreement between models only.
Numbers: digit runs; Arabic-Indic (٠-٩) and Persian (۰-۹) digits mapped to 0-9 for value matching; the share of
non-Latin digits is reported separately so digit-script changes stay visible.
"""
import collections, glob, gzip, json, os, re, sys, unicodedata
from rapidfuzz.distance import Levenshtein

HERE = os.path.dirname(os.path.abspath(__file__))
EXPORT = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/05-recherche-ocr/data/pages-text.tsv.gz")
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
AR_DIAC = re.compile(r"[ً-ٰٟـ]")


def text_of(rec):
    return "".join(b.get("text", "") for b in rec["response"]["output"]["message"]["content"])


def digits(s):
    return re.findall(r"\d+", s.translate(DIG))


def nonlatin_digit_share(s):
    n = len(re.findall(r"[0-9]", s)); m = len(re.findall(r"[٠-٩۰-۹]", s))
    return m / (n + m) if n + m else 0.0


def words(s, lang):
    s = s.replace("⏎", " ")
    if lang == "ar":
        s = unicodedata.normalize("NFKC", s)
        s = AR_DIAC.sub("", s.translate(DIG))
        s = re.sub(r"[0-9]", " ", s)
        s = re.sub(r"[اأإآٱء]", "", s).replace("ة", "ه").replace("ى", "ي")
        return re.findall(r"[ء-ي]+", s)
    s = unicodedata.normalize("NFC", s)
    return re.findall(r"[A-Za-zÀ-ÿŒœ]+|\d+", s)


def bag_prf(pred, gold):
    P, G = collections.Counter(pred), collections.Counter(gold)
    tp = sum((P & G).values())
    p = tp / max(1, sum(P.values())); r = tp / max(1, sum(G.values()))
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def load_native(keys):
    want = {(sha, int(pg)) for sha, pg in keys}
    out = {}
    with gzip.open(EXPORT, "rt", encoding="utf-8") as f:
        next(f)
        for line in f:
            sha, page, eng, *_rest = line.split("\t", 3)
            if (sha, int(page)) in want and eng in ("pdf_native", "pdf_native_ar"):
                out[(sha, int(page))] = line.rstrip("\n").split("\t", 8)[8]
    return out


def main(variants):
    truth = json.load(open(os.path.join(HERE, "inputs", "truth-tokens.json")))
    recs = []
    for v in variants:
        for p in glob.glob(os.path.join(HERE, "runs", v, "*", "*.json")):
            r = json.load(open(p)); r["_text"] = text_of(r); recs.append(r)
    native = load_native({(r["page"]["sha256"], r["page"]["page"]) for r in recs})
    rows = []
    by_page = collections.defaultdict(dict)
    for r in recs:
        pg = r["page"]; lang = pg["lang"]; t = r["_text"]; key = (pg["sha256"], pg["page"])
        row = {"variant": r["variant"], "model": r["model_key"], "page": pg["key"], "group": pg["group"], "tier": pg["tier"],
               "lang": lang, "in_tok": r["usage"].get("inputTokens"), "out_tok": r["usage"].get("outputTokens"),
               "cost": r["cost_usd"], "latency": r["latency_s"], "chars": len(t), "stop": r["response"].get("stopReason"),
               "nonlatin_digits": round(nonlatin_digit_share(t), 3), "empty": int(len(t.strip()) < 50)}
        out_d = collections.Counter(digits(t))
        tok = truth.get(f"{pg['sha256']}:{pg['page']}", [])
        ver = collections.Counter(x[1] for x in tok if x[2] == "verified")
        if ver:
            hit = sum((out_d & ver).values())
            row.update(num_truth="lexmr_verified", num_n=sum(ver.values()), num_recall=round(hit / sum(ver.values()), 4))
            allt = collections.Counter(x[1] for x in tok)
            row["num_extra"] = sum((out_d - allt).values())
            row["num_missing"] = " ".join(sorted((ver - out_d).elements()))[:200]
        elif pg["group"].startswith("exact_truth") and key in native and lang == "fr":
            g = collections.Counter(digits(native[key]))
            hit = sum((out_d & g).values())
            row.update(num_truth="fr_text_layer", num_n=sum(g.values()), num_recall=round(hit / max(1, sum(g.values())), 4),
                       num_extra=sum((out_d - g).values()), num_missing=" ".join(sorted((g - out_d).elements()))[:200])
        if pg["group"].startswith("exact_truth") and key in native:
            p, rc, f = bag_prf(words(t, lang), words(native[key], lang))
            row.update(word_p=round(p, 4), word_r=round(rc, 4), word_f1=round(f, 4))
            if lang == "fr":
                a = " ".join(native[key].replace("⏎", " ").split()); b = " ".join(t.split())
                row["cer_ordered"] = round(Levenshtein.normalized_distance(b, a), 4)
        rows.append(row)
        by_page[(r["variant"], pg["key"])][r["model_key"]] = r
    agree = {}
    for (v, pk), ms in by_page.items():
        names = sorted(ms)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                ta, tb = ms[a]["_text"], ms[b]["_text"]; lang = ms[a]["page"]["lang"]
                _, _, wf = bag_prf(words(ta, lang), words(tb, lang))
                _, _, nf = bag_prf(digits(ta), digits(tb))
                agree[(v, pk, a, b)] = (round(wf, 4), round(nf, 4))
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    cols = ["variant", "model", "page", "group", "tier", "lang", "in_tok", "out_tok", "cost", "latency", "chars", "stop", "empty",
            "nonlatin_digits", "num_truth", "num_n", "num_recall", "num_extra", "num_missing", "word_p", "word_r", "word_f1", "cer_ordered"]
    with open(os.path.join(HERE, "results", "scores.tsv"), "w", encoding="utf-8") as f:
        f.write("\t".join(cols) + "\n")
        for row in sorted(rows, key=lambda x: (x["variant"], x["page"], x["model"])):
            f.write("\t".join(str(row.get(c, "")) for c in cols) + "\n")
    with open(os.path.join(HERE, "results", "agreement.tsv"), "w", encoding="utf-8") as f:
        f.write("variant\tpage\tmodel_a\tmodel_b\tword_f1\tnumber_f1\n")
        for (v, pk, a, b), (wf, nf) in sorted(agree.items()):
            f.write(f"{v}\t{pk}\t{a}\t{b}\t{wf}\t{nf}\n")
    S = collections.defaultdict(list)
    for row in rows:
        S[(row["variant"], row["model"], row["lang"], row["group"] if row["group"] in ("exact_truth", "T3c") else "scan")].append(row)
    lines = ["| variant | model | lang | group | pages | numbers checked | number recall | extra numbers | word F1 | FR CER (ordered) | cost $ | out tok/page |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k in sorted(S):
        L = S[k]
        nn = sum(x.get("num_n", 0) or 0 for x in L)
        nh = sum((x.get("num_recall", 0) or 0) * (x.get("num_n", 0) or 0) for x in L)
        ex = sum(x.get("num_extra", 0) or 0 for x in L if "num_extra" in x)
        wf = [x["word_f1"] for x in L if "word_f1" in x]; ce = [x["cer_ordered"] for x in L if "cer_ordered" in x]
        lines.append(f"| {k[0]} | {k[1]} | {k[2]} | {k[3]} | {len(L)} | {nn} | {nh / nn:.4f} | {ex} | "
                     f"{(sum(wf) / len(wf)) if wf else float('nan'):.4f} | {(sum(ce) / len(ce)) if ce else float('nan'):.4f} | "
                     f"{sum(x['cost'] for x in L):.3f} | {sum(x['out_tok'] or 0 for x in L) / len(L):.0f} |" if nn else
                     f"| {k[0]} | {k[1]} | {k[2]} | {k[3]} | {len(L)} | 0 | - | - | "
                     f"{(sum(wf) / len(wf)) if wf else float('nan'):.4f} | {(sum(ce) / len(ce)) if ce else float('nan'):.4f} | "
                     f"{sum(x['cost'] for x in L):.3f} | {sum(x['out_tok'] or 0 for x in L) / len(L):.0f} |")
    A = collections.defaultdict(list)
    for (v, pk, a, b), (wf, nf) in agree.items():
        A[(v, a, b)].append((wf, nf))
    lines += ["", "| variant | pair | pages | mean word agreement | mean number agreement |", "|---|---|---|---|---|"]
    for k in sorted(A):
        L = A[k]
        lines.append(f"| {k[0]} | {k[1]} vs {k[2]} | {len(L)} | {sum(x[0] for x in L) / len(L):.4f} | {sum(x[1] for x in L) / len(L):.4f} |")
    open(os.path.join(HERE, "results", "summary.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main(sys.argv[1:] or ["full"])
