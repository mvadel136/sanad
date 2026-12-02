"""Assemble the whole-PDF readings (variant 'whole') into usable files. No AWS call.
Usage: python -I assemble.py
Outputs in outputs/whole/:
  <issue>-ar.opus-5.5.txt, <issue>-ar.gpt-6.2-sol.txt, <issue>-fr.gpt-6.2-sol.txt  (pages separated by '=== page N ===')
  <issue>-ar.number-flags.tsv : per page, numbers Opus and GPT-Sol do not agree on (for a person to check)
  SUMMARY.md : per issue: pages, agreement, flagged numbers, FR-twin cross-check
FR-twin check: the two editions carry the same acts, so a decree number / year / amount read in Arabic (3+ digits,
agreed by both readers) should also appear somewhere in the French issue. Share found = cross-language support.
"""
import collections, glob, json, os, re
HERE = os.path.dirname(os.path.abspath(__file__))
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
OUT = os.path.join(HERE, "outputs", "whole"); os.makedirs(OUT, exist_ok=True)


def load(model, lang):
    d = collections.defaultdict(dict)
    for f in glob.glob(os.path.join(HERE, "runs", "whole", model, f"{lang}-whole-*.json")):
        r = json.load(open(f)); pg = r["page"]
        issue = os.path.basename(pg["path"])[:-4]
        d[issue][pg["page"]] = "".join(b.get("text", "") for b in r["response"]["output"]["message"]["content"])
    return d


def nums(t):
    return collections.Counter(re.findall(r"\d+", t.translate(DIG)))


opus, sol, fr = load("opus-5.5", "ar"), load("gpt-6.2-sol", "ar"), load("gpt-6.2-sol", "fr")
sel = json.load(open(os.path.join(HERE, "wholepdf-selection.json")))
lines = ["| issue (AR) | year | pages read (Opus / Sol) | numbers (Opus) | agreed | flagged for a person | flag % | AR numbers ≥3 digits also in FR twin |",
         "|---|---|---|---|---|---|---|---|"]
for s in sel:
    iss = s["file"][:-4]; twin = s["twin"][:-4]
    for model, d in (("opus-5.5", opus), ("gpt-6.2-sol", sol)):
        if iss in d:
            with open(os.path.join(OUT, f"{iss}.{model}.txt"), "w", encoding="utf-8") as f:
                for p in sorted(d[iss]):
                    f.write(f"=== page {p} ===\n{d[iss][p]}\n\n")
    if twin in fr:
        with open(os.path.join(OUT, f"{twin}.gpt-6.2-sol.txt"), "w", encoding="utf-8") as f:
            for p in sorted(fr[twin]):
                f.write(f"=== page {p} ===\n{fr[twin][p]}\n\n")
    tot = agreed = flagged = 0
    agreed_all = collections.Counter()
    with open(os.path.join(OUT, f"{iss}.number-flags.tsv"), "w", encoding="utf-8") as f:
        f.write("page\tonly_opus\tonly_gpt_sol\n")
        for p in sorted(set(opus.get(iss, {})) & set(sol.get(iss, {}))):
            A, B = nums(opus[iss][p]), nums(sol[iss][p])
            tot += sum(A.values()); ag = A & B; agreed += sum(ag.values()); agreed_all += ag
            oa, ob = A - B, B - A
            flagged += sum(oa.values()) + sum(ob.values())
            if oa or ob:
                f.write(f"{p}\t{' '.join(sorted(oa.elements()))}\t{' '.join(sorted(ob.elements()))}\n")
    frn = set(re.findall(r"\d+", "\n".join(fr.get(twin, {}).values()))) if twin in fr else set()
    big = [n for n in agreed_all if len(n) >= 3]
    cross = (sum(1 for n in big if n in frn) / len(big)) if big and frn else float("nan")
    lines.append(f"| {iss} | {s['year']} | {len(opus.get(iss, {}))} / {len(sol.get(iss, {}))} of {s['n']} | {tot} | {agreed} | "
                 f"{flagged} | {100 * flagged / max(1, tot):.1f} | {100 * cross:.1f}% of {len(big)} |")
open(os.path.join(OUT, "SUMMARY.md"), "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
