"""Two-reader agreement on numbers (no AWS call). Pages with LexMR verified digits only, variant 'full'.
For a pair (A main, B witness), per page, multisets of digit runs:
  agreed = A ∩ B ; agreed_wrong = agreed - all_truth_tokens ; A_missed = verified - A ; caught = A_missed ∩ B
  flagged = |A Δ B| (numbers a person would check)
Usage: python -I ensemble.py [levels...]  (levels: clean deg1 deg2 deg3)"""
import collections, glob, json, os, re, sys, itertools
HERE = os.path.dirname(os.path.abspath(__file__))
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
T = json.load(open(os.path.join(HERE, "inputs", "truth-tokens.json")))
levels = set(sys.argv[1:] or ["deg2", "deg3"])
def lvl(k): return next((l for l in ("deg3", "deg2", "deg1") if k.endswith(l)), "clean")
out = collections.defaultdict(dict)
for f in glob.glob(os.path.join(HERE, "runs", "full", "*", "*.json")):
    r = json.load(open(f)); pk = r["page"]["key"]
    if r["page"]["lang"] != "ar" or lvl(pk) not in levels: continue
    t = "".join(b.get("text", "") for b in r["response"]["output"]["message"]["content"])
    out[pk][r["model_key"]] = collections.Counter(re.findall(r"\d+", t.translate(DIG)))
models = ["opus-5.5", "gpt-6.2-sol", "sonnet-5.5", "haiku-5.5", "gemini-3.8-flash", "gemini-4-argon"]
print("levels", sorted(levels))
print(f"{'main + witness':34s} pages verified A_recall agreed agreed_wrong A_missed caught flagged flag%")
for a, b in itertools.permutations(models, 2):
    if a not in ("opus-5.5", "gpt-6.2-sol", "sonnet-5.5"): continue
    s = collections.Counter()
    for pk, ms in out.items():
        if a not in ms or b not in ms: continue
        r0 = json.load(open(glob.glob(os.path.join(HERE, "runs", "full", a, pk + ".json"))[0]))["page"]
        tok = T.get(f"{r0['sha256']}:{r0['page']}", [])
        ver = collections.Counter(x[1] for x in tok if x[2] == "verified"); allt = collections.Counter(x[1] for x in tok)
        if not ver: continue
        A, B = ms[a], ms[b]; ag = A & B
        s["pages"] += 1; s["ver"] += sum(ver.values()); s["Ahit"] += sum((A & ver).values())
        s["agreed"] += sum(ag.values()); s["agreed_wrong"] += sum((ag - allt).values())
        miss = ver - A; s["missed"] += sum(miss.values()); s["caught"] += sum((miss & B).values())
        s["flagged"] += sum(((A - B) + (B - A)).values()); s["Atotal"] += sum(A.values())
    if s["pages"]:
        print(f"{a+' + '+b:34s} {s['pages']:5d} {s['ver']:8d} {s['Ahit']/s['ver']:.4f} {s['agreed']:6d} {s['agreed_wrong']:12d} "
              f"{s['missed']:8d} {s['caught']:6d} {s['flagged']:7d} {100*s['flagged']/max(1,s['Atotal']):.1f}")
