"""Quality agent: list of pages for the second reader (Opus 5.5) = layer-1 flagged pages + a random 1% of a tier list.
Skips pages already re-read (runs/qa/opus-5.5). No AWS call.
Usage: ~/venvs/general/bin/python -I qa_list.py --tiers pages-tiers-p2.json --out qa-pages-p2.json [--skip-flags bilingual]
"""
import argparse, csv, glob, json, os, random

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--tiers", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--skip-flags", default="", help="comma list of flags that alone do not justify a re-read")
    a = ap.parse_args(); skip = set(filter(None, a.skip_flags.split(",")))
    done = {os.path.basename(f)[:-5] for f in glob.glob(os.path.join(HERE, "runs", "qa", "opus-5.5", "*.json"))}
    T = json.load(open(os.path.join(HERE, a.tiers))); tkeys = {p["key"] for p in T}
    pages = {}
    for f in glob.glob(os.path.join(HERE, "runs", "*", "gpt-6.2-sol", "*.json")):
        v = f.split(os.sep)[-3]
        if v != "qa" and os.path.basename(f)[:-5] in tkeys:
            pages[os.path.basename(f)[:-5]] = (v, json.load(open(f))["page"])
    out, seen = [], set(done)
    for r in csv.DictReader((l for l in open(os.path.join(HERE, "QUALITY-FLAGS-L1.tsv")) if not l.startswith("#")), delimiter="\t"):
        k = r["key"]; fl = set(r["flags"].split("+"))
        if k in seen or k not in pages or not (fl - skip):
            continue
        v, pg = pages[k]; out.append(dict(pg, why="flag:" + r["flags"], variant_main=v)); seen.add(k)
    random.seed(20261123)
    smp = [p for p in random.sample(T, round(len(T) * 0.01)) if p["key"] not in seen and p["key"] in pages]
    out += [dict(pages[p["key"]][1], why="random1pct", variant_main=pages[p["key"]][0]) for p in smp]
    json.dump(out, open(os.path.join(HERE, a.out), "w"), ensure_ascii=False)
    print(len(out), "pages:", sum(o["why"] != "random1pct" for o in out), "flagged +", len(smp), "random")


if __name__ == "__main__":
    main()
