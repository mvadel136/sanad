"""Post-fix of amendment targets (no LLM): when the target read by the model is not in the act index, re-read every act reference
in the operation's verbatim quote (act_index.REF) and keep the one that exists in the index (same class first). Recomputes the
checks and the confidence, rewrites amend-extract.jsonl (original kept as .orig) and the sonnet-article events of legal_graph.sqlite.
Usage: ~/venvs/general/bin/python -I fix_targets.py
"""
import json, os, re, shutil, sqlite3, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from act_index import REF, REF_CLASS, split_num, DIG
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
A = sqlite3.connect(f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro", uri=True); G = sqlite3.connect(os.path.join(D, "legal_graph.sqlite"))
exists = lambda tc, n, y: bool(A.execute("select 1 from act where type_class=? and number=? and number_year=? limit 1", (tc, n, y)).fetchone())


CONTRARY = re.compile(r"contrair|المخالفة|المنافية|المخالف", re.I)
SCOPE = re.compile(r"en ce qui concerne|pour ce qui concerne|dispositions relatives|en tant qu.|المتعلقة ب|المتعلق ب|فيما يخص|فيما يتعلق|في ما يتعلق", re.I)


def refs(q):
    out = []
    for m in REF.finditer((q or "").translate(DIG)):
        n, y, _ = split_num(m.group(2), None)
        parts = [x for x in re.split(r"\s*[-–/.]\s*", m.group(2).strip()) if x]
        if y is None and len(parts) == 2 and all(x.isdigit() for x in parts):
            a_, b_ = parts
            if len(a_) == 2 and len(b_) >= 2: y, n = ("19" if int(a_) > 40 else "20") + a_, b_.lstrip("0") or "0"
            elif len(b_) == 2: y, n = ("19" if int(b_) > 40 else "20") + b_, a_.lstrip("0") or "0"
        if y:
            out.append((REF_CLASS.get(m.group(1).lower(), m.group(1).lower()), n, y))
    return out


src = os.path.join(HERE, "amend-extract.jsonl")
if not os.path.exists(src + ".orig"):
    shutil.copy(src, src + ".orig")
shutil.copy(src + ".orig", src)
L = [json.loads(l) for l in open(src)]; fixed = 0; tried = 0
for x in L:
    for o in x["ops"]:
        if not isinstance(o, dict) or "confidence" not in o or o["target_found"]:
            continue
        tried += 1
        mdig = [d.lstrip("0") or "0" for d in re.findall(r"\d+", str(o.get("target_number") or "").translate(DIG))]
        same = lambda r: r[1] in mdig and (r[2] in mdig or r[2][2:] in mdig or r[2] == str(o.get("target_date") or "")[:4])
        src_year = x["act_id"].rsplit("-", 1)[-1]
        cand = [r for r in refs(o.get("quote")) if exists(*r) and same(r) and r[2] <= src_year]
        cand.sort(key=lambda r: r[0] != o.get("target_class"))
        if cand:
            o["target_class"], o["target_number_n"], o["target_year"] = cand[0]; o["target_found"] = True; o["target_fixed_from_quote"] = True
            checks = [o["quote_found"], True] + ([o["article_found"]] if o.get("article_found") is not None else [])
            o["confidence"] = round(sum(bool(c) for c in checks) / len(checks), 2); fixed += 1
for x in L:
    for o in x["ops"]:
        if isinstance(o, dict) and "confidence" in o and o.get("target_year") and str(o["target_year"]) > x["act_id"].rsplit("-", 1)[-1]:
            o["confidence"] = 0.0; o["impossible_chronology"] = True
with open(src, "w") as f:
    for x in L:
        f.write(json.dumps(x, ensure_ascii=False) + "\n")

ops = [o for x in L for o in x["ops"] if isinstance(o, dict) and "confidence" in o]
print(f"targets not found before: {tried}; fixed from the quote: {fixed}; target found now {sum(o['target_found'] for o in ops)}/{len(ops)}")
