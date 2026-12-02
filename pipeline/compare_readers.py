"""Quality agent, layer 2 (no API call): compare the main reader (GPT-6.2 Sol) with the second reader (Opus 5.5) on the same pages.
Usage: ~/venvs/general/bin/python -I compare_readers.py --list qa-pages.json --out QUALITY-FLAGS.tsv
For each page: multisets of digit runs (Arabic-Indic digits normalised; HTML markup removed). A number read by only one reader is
listed for a human/second look. Never picks a winner automatically. Summary: agreement rate on numbers, pages with disagreements,
split by why the page was chosen (flag vs random sample).
"""
import argparse, collections, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def text(path):
    r = json.load(open(path))
    t = "".join(b.get("text", "") for b in r["response"]["output"]["message"]["content"])
    t = re.sub(r"<[^>]{0,200}>", " ", t)
    return t.translate(DIG)


def nums(t):
    return collections.Counter(re.sub(r"[ .,]", "", m) for m in re.findall(r"\d+(?:[ .,]\d{3})*", t) if len(re.sub(r"\D", "", m)) >= 2)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--list", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    L = json.load(open(a.list))
    stats = collections.defaultdict(lambda: collections.Counter())
    with open(a.out, "w", encoding="utf-8") as o:
        o.write("key\twhy\tfile\tpage\tlang\tnumbers_agreed\tonly_gpt\tonly_opus\n")
        for p in L:
            g = os.path.join(HERE, "runs", p["variant_main"], "gpt-6.2-sol", p["key"] + ".json")
            q = os.path.join(HERE, "runs", "qa", "opus-5.5", p["key"] + ".json")
            if not (os.path.exists(g) and os.path.exists(q)):
                continue
            A, B = nums(text(g)), nums(text(q))
            ag = sum((A & B).values()); oa = A - B; ob = B - A
            s = stats[p["why"]]; s["pages"] += 1; s["agreed"] += ag; s["only_gpt"] += sum(oa.values()); s["only_opus"] += sum(ob.values())
            s["pages_with_diff"] += bool(oa or ob)
            if oa or ob:
                o.write(f"{p['key']}\t{p['why']}\t{os.path.basename(p['path'])}\t{p['page']}\t{p['lang']}\t{ag}\t"
                        f"{' '.join(sorted(oa.elements()))[:300]}\t{' '.join(sorted(ob.elements()))[:300]}\n")
    for why, s in stats.items():
        tot = s["agreed"] + max(s["only_gpt"], s["only_opus"])
        print(f"{why}: pages {s['pages']}, numbers agreed {s['agreed']}, only GPT {s['only_gpt']}, only Opus {s['only_opus']}, "
              f"agreement {s['agreed'] / max(1, tot):.1%}, pages with a difference {s['pages_with_diff']}")


if __name__ == "__main__":
    main()
