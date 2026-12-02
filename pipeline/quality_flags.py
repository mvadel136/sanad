"""Quality agent, layer 1 (free): flag suspicious new-OCR pages. Flags only, never corrects (LLM post-correction invents errors).
Usage: ~/venvs/general/bin/python -I quality_flags.py [--variants tiers,prio,...] > QUALITY-FLAGS-L1.tsv
Checks per page read by GPT-6.2 Sol:
  stop      the model did not finish (stopReason != end_turn)
  short     new text < 40% of the old text length, when the old text is long (>= 1,200 chars)
  loop      the same line (>= 15 chars) 4+ times in a row
  script    Arabic page with < 40% Arabic letters, or French page with > 30% Arabic letters
  numbers   >= 3 long numbers (5+ digits, e.g. amounts) of the born-digital/old text missing from the new text, on pages whose old
            text is a born-digital layer (reliable letters) -> possible dropped table cells
  bilingual act numbers (NNN-YYYY) on an Arabic page absent from the French edition of the same issue (French text: born-digital
            layer or new OCR only)
Output: TSV key, file, page, lang, tier, flags, detail. Pages with flags go to Opus as second reader (layer 2).
"""
import argparse, collections, glob, json, os, re, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__))
IDX = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/05-recherche-ocr/data/index.sqlite")
ACT = re.compile(r"(?<![\d])(?<!\d[/.\-])(\d{1,4})\s*[-–/.]\s*((?:19|20)\d{2})(?!\d|[/.\-]\d)|(?<![\d])(?<!\d[/.\-])((?:19|20)\d{2})\s*[-–/.]\s*(\d{1,4})(?!\d|[/.\-]\d)")
BIS = re.compile(r"\s*(?:bis|مكرر)\b", re.I)
AR = re.compile(r"[؀-ۿ]"); LAT = re.compile(r"[A-Za-zÀ-ÿ]")
TAG = re.compile(r"<[^>]+>")


def acts(t):
    s = set()
    for a, b, y, n in ACT.findall(BIS.sub("", TAG.sub(" ", t))):
        num, yr = (a, b) if a else (n, y)
        if num.lstrip("0") and int(num) < 1000:
            s.add((int(num), yr))
    return s


def longnums(t):
    return {re.sub(r"\D", "", m) for m in re.findall(r"\d{1,3}(?:[ .,]\d{3})+|\d{5,}", TAG.sub(" ", t))}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--variants", default="tiers"); a = ap.parse_args()
    new = {}
    for v in a.variants.split(","):
        for f in glob.glob(os.path.join(HERE, "runs", v, "gpt-6.2-sol", "*.json")):
            r = json.load(open(f)); pg = r["page"]
            if pg.get("image"):
                continue
            new[(os.path.basename(pg["path"]), pg["page"])] = (pg, r["response"].get("stopReason"),
                                                                "".join(b.get("text", "") for b in r["response"]["output"]["message"]["content"]))
    files = {k[0] for k in new} | {k[0].replace("-ar.pdf", ".pdf") for k in new} | {k[0][:-4] + "-ar.pdf" for k in new}
    old = {}; fr_ed = collections.defaultdict(set); fr_ok = collections.Counter(); fr_all = collections.Counter()
    c = sqlite3.connect(f"file:{IDX}?mode=ro", uri=True)
    for fn, p, eng, raw in c.execute("select file, page, engine, raw from page"):
        if fn not in files:
            continue
        raw = raw.replace(" ⏎ ", "\n"); old[(fn, p)] = (eng, raw)
    for (fn, p), (eng, raw) in old.items():
        fr_all[fn] += 1
        t = new[(fn, p)][2] if (fn, p) in new else (raw if eng == "pdf_native" else None)
        if t is not None:
            fr_ok[fn] += 1; fr_ed[fn] |= acts(t)
    print("key\tfile\tpage\tlang\ttier\tflags\tdetail")
    n = collections.Counter()
    for (fn, p), (pg, stop, t) in sorted(new.items()):
        flags, det = [], []
        oeng, otext = old.get((fn, p), ("none", ""))
        if stop != "end_turn":
            flags.append("stop"); det.append(str(stop))
        plain = TAG.sub(" ", t)
        if len(otext) >= 1200 and len(plain.strip()) < 0.4 * len(otext):
            flags.append("short"); det.append(f"{len(plain)}/{len(otext)}")
        L = [l.strip() for l in plain.splitlines() if l.strip()]
        run, best, bl = 1, 1, ""
        for i in range(1, len(L)):
            run = run + 1 if L[i] == L[i - 1] and len(re.findall(r"\w", L[i])) >= 10 else 1
            if run > best:
                best, bl = run, L[i]
        if best >= 4:
            flags.append("loop"); det.append(f"x{best} {bl[:40]}")
        na, nl = len(AR.findall(plain)), len(LAT.findall(plain)); oa, ol = len(AR.findall(otext)), len(LAT.findall(otext))
        if na + nl > 200 and oa + ol > 300 and oeng in ("pdf_native", "pdf_native_ar"):
            share, oshare = na / (na + nl), oa / (oa + ol)
            if abs(share - oshare) > 0.5:
                flags.append("script"); det.append(f"ar_share new={share:.2f} old={oshare:.2f}")
        if oeng in ("pdf_native", "pdf_native_ar") and pg["lang"] == "fr":
            miss = longnums(otext) - longnums(t)
            if len(miss) >= 3:
                flags.append("numbers"); det.append(",".join(sorted(miss)[:4]))
        twin = fn.replace("-ar.pdf", ".pdf") if fn.endswith("-ar.pdf") else fn[:-4] + "-ar.pdf"
        if fr_all[twin] and fr_ok[twin] / fr_all[twin] >= 0.95:
            miss = [f"{x}-{y}" for x, y in acts(t) if (x, y) not in fr_ed[twin]]
            if miss:
                flags.append("bilingual"); det.append(",".join(miss[:4]))
        for f_ in flags:
            n[f_] += 1
        if flags:
            print(f"{pg['key']}\t{fn}\t{p}\t{pg['lang']}\t{pg.get('tier', '')}\t{'+'.join(flags)}\t{' | '.join(det)}")
    print(f"# pages {len(new)}; by check {dict(n)}", file=sys.stderr)


if __name__ == "__main__":
    main()
