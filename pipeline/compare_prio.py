"""Numbers where GPT-6.2 Sol and Gemini 3.1 Pro disagree on the priority Arabic scans. No API call.
Output: outputs/prio-ar-number-flags.tsv (page, numbers only in Sol, numbers only in Gemini Pro) + summary."""
import collections, glob, json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
def load(m):
    d = {}
    for f in glob.glob(os.path.join(HERE, "runs", "prio", m, "ar-*.json")):
        r = json.load(open(f)); t = "".join(b.get("text", "") for b in r["response"]["output"]["message"]["content"])
        t = re.sub(r"<[^>]{0,200}>", " ", t)
        t = re.sub(r"^\s*\|?[\s:\-|]+\|?\s*$", " ", t, flags=re.M)
        d[r["page"]["key"]] = (r["page"], t)
    return d
S, G = load("gpt-6.2-sol"), load("gemini-3.1-pro-preview")
tot = ag = fl = pages = flagged_pages = 0
with open(os.path.join(HERE, "outputs", "prio-ar-number-flags.tsv"), "w", encoding="utf-8") as f:
    f.write("page_key\tconfirmed_page\tonly_gpt_sol\tonly_gemini_pro\n")
    for k in sorted(set(S) & set(G)):
        pg, a = S[k]; _, b = G[k]
        A = collections.Counter(re.findall(r"\d+", a.translate(DIG))); B = collections.Counter(re.findall(r"\d+", b.translate(DIG)))
        pages += 1; tot += sum(A.values()); ag += sum((A & B).values())
        oa, ob = A - B, B - A; n = sum(oa.values()) + sum(ob.values()); fl += n
        if n:
            flagged_pages += 1
            f.write(f"{k}\t{pg.get('confirmed_page')}\t{' '.join(sorted(oa.elements()))}\t{' '.join(sorted(ob.elements()))}\n")
print(f"pages compared {pages}; numbers (Sol) {tot}; agreed {ag} ({100*ag/max(1,tot):.1f}%); disagreements {fl}; pages with a disagreement {flagged_pages}")
